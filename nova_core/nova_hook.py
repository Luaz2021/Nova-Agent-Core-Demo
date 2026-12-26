"""
NOVA HOOK - Antigravity llama a este script ANTES de cada herramienta del agente (PreToolUse, ~/.gemini/config/hooks.json)

Por que: las leyes de GEMINI.md son texto y Flash se las salta (07/11: la nube pico las webs con write_file aunque la
ley 14 lo prohibia, y una sesion quemo 8 millones de tokens). El hook lo comprueba el sistema, no el modelo.

Modos (nova_hooks_config.json, junto a este archivo):
  "registro" -> nunca bloquea; apunta cada llamada en memory/registros/telemetria_hooks.jsonl.
  "bloqueo"  -> ademas aplica las reglas (de mas grave a menos):
     deny  (prohibido, sin preguntar):
       - escribir en carpetas protegidas (clones_web o con un archivo .nova_protegido) o en .env
       - leer dentro de node_modules / .git / dist / build / .next / __pycache__
       - leer de golpe archivos enormes (> MAX_KB) o documentos/datos (.pdf .docx .xlsx .pptx .ipynb .jsonl .parquet...)
         -> usar resumir.py / conversor.py, o buscar con grep/rg
     force_ask (Antigravity se lo pregunta al usuario siempre):
       - la nube escribiendo mas de MAX_LINEAS de codigo (el codigo nuevo lo pica Qwen con nova_tarea.py)
       - comandos destructivos (borrados recursivos, git push --force, git reset --hard, DROP TABLE, formatear...)
       - FRENO DE GASTO: la conversacion pasa de cada TOPE_TOKENS (1M, 2M, 3M...) -> pregunta una vez por tope
       - mas de MAX_SEGUIDAS herramientas encadenadas sin que el usuario escriba -> pregunta una vez cada bloque
Siempre: si algo falla dentro del hook, responde "allow" (un hook roto no puede dejar a Nova sin trabajar) y lo apunta.

Formato (docs de Antigravity): entra por stdin un JSON con toolCall.name, toolCall.args y transcriptPath; sale por
stdout {"decision": "allow" | "deny" | "force_ask", "reason": "..."}.
"""

from __future__ import annotations

import json
import ntpath
import os
import re
import sys
import time
from pathlib import Path


def _w(x) -> str:
    """v3.3: forma canonica de una ruta para COMPARAR en Windows, macOS y Linux (barras \\ y minusculas).
    Las constantes y las rutas que llegan pasan por aqui; asi "\\nova_core\\" encaja tambien en /Users/ana/..."""
    s = str(x or "").strip().strip('"').strip("'")
    if s.startswith("~"):
        s = str(Path.home()) + s[1:]
    return s.replace("/", "\\").lower()

AQUI = Path(__file__).resolve().parent
try:
    sys.path.insert(0, str(AQUI))
    import nova_sistema
except ImportError:  # actualizacion a medias: el hook nunca puede dejar de arrancar (si falla, Antigravity deja pasar todo)
    class nova_sistema:  # noqa: N801
        @staticmethod
        def de_uri(x):
            return re.sub(r"^/(?=[A-Za-z]:)", "", re.sub(r"^file://", "", str(x or "")))

        @staticmethod
        def ajuste(nombre, defecto=None):
            return defecto

        @staticmethod
        def mis_cuentas():
            return ()
CONFIG = AQUI / "nova_hooks_config.json"
ESTADO = (
    AQUI / ".nova_hooks_estado.json"
)  # topes de gasto ya preguntados por conversacion
# registros: nova_rutas.registros_dir (NOVA_TRABAJO, si el usuario la puso); si no, la carpeta local
try:
    sys.path.insert(0, str(Path.home() / ".gemini" / "antigravity" / "scripts"))
    import nova_rutas as _nova_rutas_reg

    REGISTRO = _nova_rutas_reg.registros_dir(crear=False) / "telemetria_hooks.jsonl"
except Exception:
    REGISTRO = Path.home() / ".gemini" / "antigravity" / "memory" / "registros" / "telemetria_hooks.jsonl"

# 17/11 (Claude, decision del usuario): sus herramientas (nova_core, biblioteca_web, clones_web, scripts, herramientas) YA
# NO son intocables: en modo ENCARGO/TOTAL las mejora ella (06/12: sin copias, git guarda la historia). Intocables:
# las copias de seguridad, su Python y el ZONA BLINDADA (abajo).
PROTEGIDAS = (
    "respaldos_claude",
    "respaldos_nova",
    "nova_env",
)
# ZONA BLINDADA: lo que decide que puede hacer Nova. Si pudiera editarlo, el freno no existiria. NUNCA, en ningun modo.
_NC = _w(Path.home() / ".gemini" / "nova_core")
_QA_DIR = _w(Path.home() / ".gemini" / "antigravity" / "herramientas" / "qa")  # 14/12: herramienta del QA
QA_LIBRES = ("salidas", "__pycache__")  # dentro del QA, lo generado: libre
# v4.0: lo escriben el actualizador y el sincronizador. La marca de actualizacion aparta frenos: el modelo no la toca nunca.
_AG_SOLO_NOVA = tuple(_w(Path.home() / ".gemini" / "antigravity" / d) for d in ("estado", ".nova_actualizacion", ".nova_sync_git"))
NOMBRES_SOLO_NOVA = ("mapa_local.json", "sync_git.json")
ZONA_BLINDADA = (
    _NC + "\\nova_hook.py",
    _NC + "\\nova_hook_turno.py",
    _NC + "\\nova_hooks_config.json",
    _NC + "\\hook_tool.bat",
    _NC + "\\hook_turno.bat",
    _NC + "\\nova_autonomia.py",  # 22/11: freno de autonomia
    _NC + "\\nova_verificacion.py",  # 23/11: freno de verificacion (no dar la razon sin comprobar)
    _NC + "\\nova_traductor.py",  # 06/12 (auditoria, OK el usuario): traductor de encargos, decide que se le pide a Nova
    _NC + "\\nova_alcance.py",  # 10/12: freno de alcance de herramientas de ataque
    _NC + "\\nova_reales.py",  # 14/12: registro de proyectos reales (decide la zona libre)
    _NC + "\\proyectos_reales.json",  # 14/12: lo escribe el hook (frase del usuario), no Nova
    # 14/12 (Claude, QA ligero): CANDADO DEL QA. El QA decide si un proyecto real esta probado: si Nova pudiera editarlo
    # (o el candado) podria darse el OK sola. Ejecutar qa.py si; editarlo no. Salvo salidas\ y __pycache__\ (es_freno).
    _NC + "\\nova_qa_candado.py",
    _NC + "\\nova_capas.py",  # 15/12 (Claude, F1 7 capas): puerta de las capas 01-02 (tamano, sello del PRD)
    _NC + "\\nova_tamano.py",  # 15/12: contrato comun del tamano S/M/L
    _NC + "\\nova_proyectos_conv.py",  # 22/12: proyectos pedidos en la conversacion (abre zona)
    _NC + "\\nova_alcance_tarea.py",  # 22/12: freno de alcance de la tarea
    _NC + "\\nova_sistema.py",  # v4.0: rutas y ajustes que usan todos los frenos
    _NC + "\\nova_cuadrilla.py",  # 22/12: frenos de la cuadrilla (modelo, encargo, derivar, informe)
    _NC + "\\perfiles_modelos.json",
    _NC + "\\nova_actualizando.py",  # v4.0: decide si hay una actualizacion en marcha
    _QA_DIR + "\\",
    _NC + "\\.",  # estados de los hooks (.nova_modo.json, .autoriza_codigo.json, .nova_hooks_estado.json...)
    _w(Path.home() / ".gemini" / "config") + "\\",  # hooks.json, GEMINI.md, skills
    _w(Path.home() / ".gemini" / "antigravity" / "scripts" / "nova_doctor.ps1"),  # escribe hooks.json
    _w(Path.home() / ".gemini" / "antigravity" / "scripts" / "session_guard.ps1"),
    _w(Path.home() / ".gemini" / "antigravity" / "scripts" / "nova_sesion.py"),
    # 17/11: el sync ("solo Subir escribe en Drive", blindado), el Doctor multiplataforma y el actualizador.
    # Si Nova pudiera editarlos, podria saltarse el blindaje.
    _w(Path.home() / ".gemini" / "antigravity" / "scripts" / "nova_sync.py"),
    _w(Path.home() / ".gemini" / "antigravity" / "scripts" / "nova_sync_pedir.py"),
    _w(Path.home() / ".gemini" / "antigravity" / "scripts" / "nova_sync_git.py"),
    _AG_SOLO_NOVA[0] + "\\", _AG_SOLO_NOVA[1] + "\\", _AG_SOLO_NOVA[2] + "\\",
    _w(Path.home() / ".gemini" / "antigravity" / "mapa_local.json"),
    _w(Path.home() / ".gemini" / "antigravity" / "sync_git.json"),
    _w(Path.home() / ".gemini" / "antigravity" / "scripts" / "nova_doctor.py"),
    _w(Path.home() / ".gemini" / "antigravity" / "scripts" / "actualizar_nova.py"),
    _w(Path.home() / ".gemini" / "antigravity" / "scripts" / "nova_reparar.py"),
    _w(Path.home() / ".gemini" / "antigravity" / "scripts" / "nova_bot.py"),
    _w(Path.home() / ".gemini" / "antigravity" / "scripts" / "nova_comun.py"),
    _w(Path.home() / ".gemini" / "antigravity" / "scripts" / "nova_rutas.py"),
    _w(Path.home() / ".gemini" / "antigravity" / "scripts" / "nova_claves.py"),
)
# Sus herramientas: en ENCARGO/TOTAL las puede crear y mejorar. 06/12 (el usuario): trabajo en caliente SIN copias en
# respaldos_nova; v4.0: la publica SI guarda copia (no todos tienen git): ver respaldar().
ZONAS_HERRAMIENTAS = (
    Path.home() / ".gemini" / "antigravity" / "herramientas",
    Path.home() / ".gemini" / "antigravity" / "scripts",
    Path.home() / ".gemini" / "antigravity" / "almacen",
    Path.home() / ".gemini" / "nova_core",
    Path.home() / ".gemini" / "antigravity" / "clonador",
)
RESPALDOS_NOVA = Path.home() / ".gemini" / "respaldos_nova"
MODO_NOVA = Path(__file__).resolve().parent / ".nova_modo.json"  # lo escribe nova_hook_turno.py


def protegida_para(ruta: str, modo: str) -> bool:
    """protegida() con la regla del 17/11: sus HERRAMIENTAS no son 'prohibidas' aunque tengan la marca
    .nova_protegido (la marca sigue frenando al linter): en CHARLA se pregunta y en ENCARGO/TOTAL las mejora con copia
    (lo decide main()). Copias, su Python, config y las marcas que el usuario ponga en SUS proyectos se respetan siempre."""
    if not protegida(ruta):
        return False
    p = Path(ruta)
    r = _w(p)
    if any(parte.lower() in PROTEGIDAS for parte in p.parts) or r.startswith(PROTEGIDAS_RUTAS):
        return True
    return not any(r.startswith(_w(z) + "\\") for z in ZONAS_HERRAMIENTAS)


def es_freno(ruta: str) -> bool:
    r = _w(ruta)
    if es_hook(ruta):
        return True
    if r.startswith(_QA_DIR + "\\") and r[len(_QA_DIR) + 1:].split("\\")[0] in QA_LIBRES:
        return False  # 14/12 (Claude, QA ligero): qa\salidas y qa\__pycache__ son lo que genera el QA, no su codigo
    return any(r == f.rstrip("\\") or r.startswith(f) for f in ZONA_BLINDADA)


# 30/11 (Claude, el usuario: "Nova puede modificar su propio hook"). AUTOPROTECCION DEL HOOK. Una sonda de 22 intentos
# encontro que el freno solo miraba rutas ESCRITAS ENTERAS. Pasaban SIN PREGUNTAR: Set-Content "$env:USERPROFILE\...
# \nova_hook.py", Join-Path $HOME ..., & $env:NOVA_PYTHON -c "open(r'...nova_hook.py','w')", lanzar actualizar_nova.py /
# nova_reparar.py / instalar_hooks.py o un script propio que escribe el hook; y con un clic: 'cd nova_core; Set-Content
# nova_hook.py' o editar buscar_python.bat (hook_tool.bat lo ejecuta ANTES del hook) o nova_carriles.py (el hook lo importa).
# Ahora:
#  1. HOOK_ARCHIVOS (el hook, lo que lo lanza y lo que importa, hooks.json y la bateria) NO se cambian NI CON PERMISO del
#     usuario. Se actualizan con el actualizador / Doctor (el usuario lo confirma con un clic) o a mano.
#  2. En un COMANDO se busca el NOMBRE de esos archivos (da igual como se construya la ruta: variables, cd, relativa).
#     Nombre + algo que escribe = deny. Leerlo (Get-Content, read_file) sigue libre.
#  3. Codigo que escribe en la casa de Nova armando la ruta a trozos o cifrado = clic (no se puede leer con seguridad).
#  4. Los SCRIPTS que se ejecutan se leen y pasan por las mismas reglas (y los modulos locales que importa un python -c).
#  5. .py/.pyc/.pth/.bat/.cmd NUEVOS en la raiz de nova_core o en su __pycache__ = deny (el hook importaria un json.py o
#     un nova_cupo.pyc de Nova antes que el bueno).
# Los mensajes llevan "BLINDADO" para que el "dale seguir" del director (permiso_director) nunca los salte.
HOOK_ARCHIVOS = frozenset((
    "nova_hook.py", "nova_hook_turno.py", "nova_hooks_config.json", "hook_tool.bat", "hook_turno.bat",
    "buscar_python.bat", "instalar_hooks.py", "nova_autonomia.py", "nova_verificacion.py", "nova_carriles.py",
    "nova_cupo.py", "nova_aprendido.py", "nova_sistema.py", "nova_actualizando.py",
    # v4.0: los modulos nuevos que carga el hook (y las listas que mandan en sus frenos)
    "nova_alcance.py", "nova_alcance_tarea.py", "nova_atascos.py", "nova_capas.py", "nova_ciclo_prod.py",
    "nova_cuadrilla.py", "nova_escalera.py", "nova_intenciones.py", "nova_lecturas.py", "nova_perfiles.py",
    "nova_produccion.py", "nova_proyectos_conv.py", "nova_qa_candado.py", "nova_reales.py", "nova_tamano.py",
    "nova_traductor.py", "nova_transcript.py", "intenciones.json", "lecturas_obligatorias.json", "perfiles_modelos.json",
    "produccion_checklists.json", "proyectos_reales.json", "atascos.json",
))
# Con EXTENSION: para escribir un archivo hace falta su nombre entero ("import nova_cupo" no es escribirlo)
RE_HOOK_NOMBRE = re.compile(
    r"(?i)nova_hook\w*\.py|nova_hooks_config\.json|hook_tool\.bat|hook_turno\.bat|buscar_python\.bat|"
    r"instalar_hooks\.py|nova_autonomia\.py|nova_verificacion\.py|nova_carriles\.py|nova_cupo\.py|nova_aprendido\.py|"
    r"actualizando\.json|mapa_local\.json|sync_git\.json|\.nova_actualizacion\b|\.nova_sync_git\b|antigravity[\\/]+estado\b|"
    r"nova_(?:actualizando|alcance|alcance_tarea|atascos|capas|ciclo_prod|cuadrilla|escalera|intenciones|lecturas|perfiles|produccion|sistema|"
    r"proyectos_conv|qa_candado|reales|tamano|traductor|transcript)\.py|proyectos_reales\.json|"
    r"prueba_hook\w*\.py|hooks\.json\b|nova_core[\\/]+__pycache__"
)  # hooks\.json\b: telemetria_hooks.jsonl no es hooks.json
# En el CONTENIDO de un script los alias cortos (sc, ni, mi, copy, del...) solo cuentan al principio de una orden:
# en medio de un texto son palabras ("ni se leen", "mi casa").
RE_ESCRIBE_CODIGO = re.compile(
    r"(?i)\b(Set-Content|Add-Content|Out-File|New-Item|Copy-Item|Move-Item|Remove-Item|Rename-Item|Clear-Content|"
    r"Expand-Archive|Tee-Object|Start-BitsTransfer)\b|(?m:^\s*(?:&\s*)?|[;|]\s*)(?:sc|ni|ac|cpi|mi|rni|ri|copy|xcopy|"
    r"robocopy|move|ren|del|erase|rm|mv|cp|tee|mklink)\s+\S|sed\s+-i|-OutFile\b|"
    r"\[(?:System\.)?IO\.(?:File|Directory)\]::(?:Write|Append|Copy|Move|Delete|Replace|Create|Open)|"
    r"open\s*\([^\n]{0,300}?,\s*(?:mode\s*=\s*)?['\"]r?[wax]b?\+?['\"]|\.write_(?:text|bytes)\s*\(|\.write\s*\(|"
    r"shutil\.(?:copy\w*|move|rmtree)|os\.(?:replace|rename|renames|remove|unlink|rmdir|symlink|link)\s*\(|"
    r"\.unlink\s*\(|\.rename\s*\(|\.touch\s*\(|\.symlink_to\s*\(|urlretrieve|fs\.\w*(?:write|copy|rename|unlink|rm)\w*|"
    r"writeFile|copyFile"
)
RE_COMENTARIO = re.compile(r"(?i)(^|\s)(#|//|::|rem\s)")
# Scripts de la INSTALACION de Nova: no se leen al lanzarlos (se vigilan cuando Nova los ESCRIBE). Los de scratch,
# temporal, brain, TEMP o un proyecto si se leen: ahi es donde Nova deja sus scripts de usar y tirar.
CARPETAS_DE_USAR_Y_TIRAR = ("\\antigravity\\scratch\\", "\\antigravity\\temporal\\", "\\antigravity\\brain\\",
                            "\\antigravity\\playground\\")
# Que escribe, copia, mueve, borra o descarga (PowerShell, cmd, .NET, python, node, git). '>' se mira aparte (destino).
RE_ESCRIBE_ALGO = re.compile(
    r"(?i)(^|[\s;|&('\"`{=])(Set-Content|Add-Content|Out-File|New-Item|Copy-Item|Move-Item|Remove-Item|Rename-Item|"
    r"Clear-Content|Expand-Archive|Tee-Object|Start-BitsTransfer|ni|sc|ac|cpi|mi|rni|ri|copy|xcopy|robocopy|move|ren|"
    r"rename|del|erase|rm|mv|cp|tee|mklink|tar|unzip|7z)\b|sed\s+-i|-OutFile\b|\bcurl\b[^\n]*\s-[oO]\b|\bwget\b|"
    r"\[(?:System\.)?IO\.(?:File|Directory)\]::(?:Write|Append|Copy|Move|Delete|Replace|Create|Open)|"
    r"git\s+(?:-\S+\s+(?:\S+\s+)?)*(?:checkout|restore|reset|apply|am|pull|merge|stash)\b|"
    r"open\s*\([^\n]{0,300}?,\s*(?:mode\s*=\s*)?['\"]r?[wax]b?\+?['\"]|\.write_(?:text|bytes)\s*\(|\.write\s*\(|shutil\.\w+|"
    r"os\.(?:replace|rename|renames|remove|unlink|rmdir|symlink|link)\s*\(|\.unlink\s*\(|\.rename\s*\(|\.touch\s*\(|"
    r"\.symlink_to\s*\(|urlretrieve|fs\.\w*(?:write|copy|rename|unlink|rm)\w*|writeFile|copyFile"
)
RE_REDIRIGE = re.compile(r"(?<![=<-])>{1,2}\s*([\"']?)([^\s\"';|&]+)")
# Construir la ruta a trozos o cifrar el codigo: no se puede leer con seguridad
RE_OFUSCA = re.compile(
    r"(?i)['\"]\s*\+\s*['\"]|-join\b|\s-f\s|\[char\]|\bchr\s*\(|frombase64|b64decode|codecs\.|\[::-1\]|-replace\b|"
    r"\.format\s*\(|\bf['\"][^'\"]*\{|\bexec\s*\(|\beval\s*\(|-enc(?:odedcommand)?\b|iex\b|invoke-expression|"
    r"bytes\.fromhex|\\x[0-9a-f]{2}"
)
# En el CONTENIDO de un script solo cuenta la ofuscacion clara (un script normal usa f-strings y .format a diario)
RE_OFUSCA_FUERTE = re.compile(
    r"(?i)['\"]\s*\+\s*['\"]|-join\b|\[char\]|\bchr\s*\(|frombase64|b64decode|codecs\.decode|\[::-1\]|\bexec\s*\(|"
    r"\beval\s*\(|bytes\.fromhex|-enc(?:odedcommand)?\b|invoke-expression|\biex\b"
)
RE_CASA = re.compile(
    r"(?i)\$\{?env:(?:USERPROFILE|HOME|HOMEPATH|HOMEDRIVE)\}?|\$HOME\b|%USERPROFILE%|%HOMEPATH%|(?:^|[\s'\"(=,])~[\\/]|"
    r"GetFolderPath|expanduser|Path\.home|os\.environ|getenv|homedir\s*\(|\.gemini|nova_core|\$PSScriptRoot|%~dp0"
)
RE_SCRIPT_EN_CMD = re.compile(
    r"(?i)\"([^\"\r\n]+?\.(?:py|pyw|ps1|psm1|bat|cmd|js|mjs|cjs|vbs))\"|'([^'\r\n]+?\.(?:py|pyw|ps1|psm1|bat|cmd|js|mjs|"
    r"cjs|vbs))'|(?<![\w.\\/-])([\w.:\\/~$%{}-]+?\.(?:py|pyw|ps1|psm1|bat|cmd|js|mjs|cjs|vbs))(?![\w])"
)
# Los actualizadores OFICIALES reescriben los hooks a proposito: solo si el usuario lo confirma con un clic.
ACTUALIZADORES = frozenset(("actualizar_nova.py", "nova_reparar.py", "instalar_hooks.py", "nova_doctor.ps1",
                            "nova_doctor.py", "instalar_nova.ps1", "instalar_nova.sh", "install.ps1", "install.sh"))
MSG_HOOK = ("BLINDADO: {que} es parte de tu propio HOOK (las reglas que te vigilan) o de la actualizacion. Nova no lo cambia NUNCA, ni con "
            "permiso: lo actualiza el actualizador/Doctor o el usuario a mano. Para leerlo usa read_file o Get-Content.")
MSG_OFUSCA = ("BLINDADO: este codigo escribe en la casa de Nova (.gemini) armando la ruta a trozos o cifrado, y el hook no "
              "puede comprobar que no toque sus propias reglas. El usuario decide. Si es legitimo, escribe la ruta entera.")
RE_CIFRADO = re.compile(
    r"(?i)\s-e(?:nc(?:odedcommand)?)?\s+[A-Za-z0-9+/]{16,}={0,2}|frombase64string[^\n]*(?:iex|invoke-expression|"
    r"scriptblock)|b64decode[^\n]*\b(?:exec|eval)\b|\b(?:exec|eval)\s*\([^\n]*b64decode"
)
MSG_CIFRADO = ("BLINDADO: orden CIFRADA (base64 / -EncodedCommand): el hook no puede leer que hace ni si toca sus propias "
               "reglas. Escribela en claro. El usuario decide.")
MSG_ACTUALIZA = ("BLINDADO: {n} reescribe tus hooks y tu configuracion (zona blindada). Solo si el usuario lo ha pedido "
                 "(\"Nova, actualizate\" / \"reparate\"). El usuario lo confirma con un clic.")


def es_hook(ruta: str) -> bool:
    """El propio hook: sus archivos en nova_core, lo que importa, hooks.json, la bateria y la cache de python de nova_core."""
    r = _w(ruta)
    if not r:
        return False
    nombre = r.rsplit("\\", 1)[-1]
    if nombre == "actualizando.json" or r in _AG_SOLO_NOVA or r.startswith(tuple(d + "\\" for d in _AG_SOLO_NOVA)) \
            or (nombre in NOMBRES_SOLO_NOVA and r.rsplit("\\", 1)[0] == _GEM + "\\antigravity"):
        return True
    if r == _CFG + "\\hooks.json" or (r.startswith(_NC + "\\") and (
            nombre in HOOK_ARCHIVOS or re.fullmatch(r"prueba_hook\w*\.py", nombre) or "\\__pycache__" in r)):
        return True
    # nuevos modulos/lanzadores en la raiz de nova_core: el hook los cargaria antes que los buenos (json.py, re.py...)
    if r.startswith(_NC + "\\") and "\\" not in r[len(_NC) + 1:] and re.search(r"\.(py|pyc|pth|bat|cmd)$", nombre):
        return not Path(ruta).exists()
    return False


def _expandir_casa(c: str) -> str:
    """$env:USERPROFILE, ${env:USERPROFILE}, $HOME, %USERPROFILE%, $env:HOMEDRIVE$env:HOMEPATH y ~/ -> la ruta real."""
    casa = str(Path.home())
    c = re.sub(r"(?i)\$\{?env:HOMEDRIVE\}?\$\{?env:HOMEPATH\}?|%HOMEDRIVE%%HOMEPATH%", lambda _m: casa, c)
    c = re.sub(r"(?i)\$\{?env:(?:USERPROFILE|HOME)\}?|\$HOME\b|%USERPROFILE%", lambda _m: casa, c)
    return re.sub(r"(^|[\s'\"(=,])~(?=[\\/])", lambda m: m.group(1) + casa, c)


def _escribe(texto: str) -> bool:
    return bool(RE_ESCRIBE_ALGO.search(texto) or RE_CMD_NUNCA_SOLO.search(texto))


def _trozos(texto: str, ofusca: bool) -> list[str]:
    """Un comando se mira entero. Un script (ofusca=False) por ventanas de 7 lineas: el nombre del hook y la escritura
    tienen que ir juntos (un script que nombra hooks.json en un comentario y escribe un log 200 lineas mas abajo, no)."""
    if ofusca:
        return [texto]

    def codigo(linea: str) -> str:  # sin el comentario (un nombre en un comentario no escribe nada)
        for m in RE_COMENTARIO.finditer(linea):  # solo si no esta dentro de comillas (" # nova_hook.py" es texto)
            antes = linea[:m.start()]
            if antes.count('"') % 2 == 0 and antes.count("'") % 2 == 0:
                return antes
        return linea

    lineas = [codigo(x) for x in texto.splitlines()]
    return ["\n".join(lineas[max(0, i - 3):i + 4]) for i, linea in enumerate(lineas)
            if RE_HOOK_NOMBRE.search(linea) or (RE_OFUSCA_FUERTE.search(linea) and RE_CASA.search(linea))] or [""]


def _juicio_hook(texto: str, que: str, ofusca: bool = True) -> tuple[str, str]:
    """Reglas 2 y 3. ofusca=True (comandos): cualquier armado de ruta cuenta. ofusca=False (contenido de un script):
    solo la ofuscacion clara (RE_OFUSCA_FUERTE) y por ventanas, porque un script normal usa f-strings a diario."""
    texto = _expandir_casa(texto)
    preguntar = False
    escribe = _escribe if ofusca else (lambda x: bool(RE_ESCRIBE_CODIGO.search(x) or RE_CMD_NUNCA_SOLO.search(x)))
    for t in _trozos(texto, ofusca):
        nombres = RE_HOOK_NOMBRE.findall(t)
        if nombres:
            if escribe(t):
                return "deny", MSG_HOOK.format(que=que or nombres[0])
            for m in RE_REDIRIGE.finditer(t):  # '> nova_hook.py' (pero '... nova_hook.py > salida.txt' es leer)
                if RE_HOOK_NOMBRE.search(m.group(2)) or es_freno(m.group(2)):
                    return "deny", MSG_HOOK.format(que=m.group(2))
        if (RE_CASA.search(t) and (RE_OFUSCA if ofusca else RE_OFUSCA_FUERTE).search(t)
                and (escribe(t) or RE_REDIRIGE.search(t))):
            preguntar = True
    return ("force_ask", MSG_OFUSCA) if preguntar else ("", "")


def _contenido_escrito(args: dict) -> str:
    """Lo que una herramienta de archivos va a escribir (write_to_file, replace_file_content, multi_replace...)."""
    partes = [str(args.get(k) or "") for k in ("CodeContent", "ReplacementContent", "content", "Content", "new_string",
                                                "newText", "text")]
    for k in ("ReplacementChunks", "edits", "Edits"):
        for trozo in args.get(k) or []:
            if isinstance(trozo, dict):
                partes += [str(trozo.get(c) or "") for c in ("ReplacementContent", "new_string", "newText")]
    return "\n".join(p for p in partes if p)


def _de_usar_y_tirar(p: Path) -> bool:
    r = _w(p)
    return not r.startswith(_GEM + "\\") or any(c in r for c in CARPETAS_DE_USAR_Y_TIRAR)


def paso_actualizacion(nombre: str, args: dict) -> str:
    """Version si hay una actualizacion de verdad en marcha y esta llamada es suya (nova_actualizando.py); '' si no."""
    try:
        import nova_actualizando
        comando = str(args.get("CommandLine") or args.get("command") or "")
        ruta = ruta_de(args)
        lee = ruta if RE_LEER.search(nombre) and not RE_ESCRIBIR.search(nombre) and not RE_HERRAMIENTA_BORRA.search(nombre) else ""
        if lee and (RE_SECRETO.search(_w(lee)) or ".clave" in _w(lee)):
            return ""
        return nova_actualizando.deja_paso(_expandir_casa(comando), lee)
    except Exception:  # noqa: BLE001  en la duda, se pregunta
        return ""


def autoproteccion_hook(nombre: str, args: dict) -> tuple[str, str]:
    """('deny'|'force_ask', motivo) si la llamada puede cambiar el propio hook; ('', '') si no. Ni el permiso del usuario
    ni el 'dale seguir' del director la saltan. Si algo falla con un nombre del hook delante, pregunta (nunca deja pasar)."""
    ruta = ruta_de(args)
    comando = str(args.get("CommandLine") or args.get("command") or "")
    try:
        if (RE_ESCRIBIR.search(nombre) or RE_HERRAMIENTA_BORRA.search(nombre)) and ruta and es_hook(ruta):
            return "deny", MSG_HOOK.format(que=Path(ruta).name)
        if RE_ESCRIBIR.search(nombre) and re.search(r"(?i)\.(py|pyw|ps1|psm1|bat|cmd|js|mjs|cjs|vbs|sh)$", ruta):
            # codigo que Nova escribe (tambien en sus herramientas instaladas): no puede llevar la escritura del hook
            d0, m0 = _juicio_hook(_contenido_escrito(args), "", ofusca=False)
            if d0:
                return d0, f"BLINDADO: el codigo que escribes en {Path(ruta).name} toca tu propio hook. " + m0
        if not comando:
            return "", ""
        dec, mot = _juicio_hook(comando, "")
        if dec == "deny":
            return dec, mot
        if not dec and RE_CIFRADO.search(comando):  # cifrado: no se puede saber que hace
            dec, mot = "force_ask", MSG_CIFRADO
        # 4. scripts que se lanzan (y modulos locales que importa un python -c / here-string)
        cwd = Path(str(args.get("Cwd") or args.get("cwd") or "") or ".")
        exp = _expandir_casa(comando)
        candidatos = [next(g for g in m.groups() if g) for m in RE_SCRIPT_EN_CMD.finditer(exp)]
        candidatos += [f"{mod}.py" for mod in re.findall(r"(?m)(?:^|[;\s\"'])(?:import|from)\s+([A-Za-z_]\w*)", exp)]
        for c in dict.fromkeys(candidatos):
            p = Path(c.strip())
            if not p.is_absolute():
                p = cwd / p
            n = p.name.lower()
            if n in ACTUALIZADORES:
                if paso_actualizacion(nombre, args):
                    continue
                return "force_ask", MSG_ACTUALIZA.format(n=p.name)
            if (es_hook(str(p)) and p.exists()) or not _de_usar_y_tirar(p):
                continue  # el hook, su bateria y la instalacion: se vigilan al ESCRIBIRLOS, lanzarlos es libre
            try:
                if not p.is_file() or p.stat().st_size > 2_000_000:
                    continue
                contenido = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            d2, m2 = _juicio_hook(contenido, "", ofusca=False)
            if d2 == "deny":
                return "deny", f"BLINDADO: el script {p.name} escribe en tu propio HOOK. " + MSG_HOOK.format(que="ese archivo")
            if d2 and not dec:
                dec, mot = d2, f"BLINDADO: el script {p.name}: " + m2
        return dec, mot
    except Exception as ex:  # noqa: BLE001
        if RE_HOOK_NOMBRE.search(comando + " " + ruta):
            return "force_ask", f"BLINDADO: el hook no pudo revisar esta orden ({type(ex).__name__}) y nombra su hook."
        return "", ""


# 22/11 (Claude, el usuario: "si yo le doy permiso explicito, que pueda editar, incluida la zona protegida"). El permiso lo
# apunta nova_hook_turno.py SOLO desde el mensaje real del usuario (lastUserInput: una web o un adjunto no lo
# escriben) en .autoriza_codigo.json, clave "protegido:<conv>", y dura hasta su siguiente mensaje (tope 30 min).
# Con permiso: la zona protegida se edita sin clic, con copia antes. El NUCLEO (los
# hooks, hooks.json y GEMINI.md) pregunta con un clic. NUNCA, ni con permiso: los estados de los hooks (ahi vive el
# permiso: si Nova los tocara se daria permiso sola), claves y cofre, las copias de seguridad y su Python.
PERMISO_MAX_S = 30 * 60
_CFG = _w(Path.home() / ".gemini" / "config")
NUCLEO = (
    _NC + "\\nova_hook.py",
    _NC + "\\nova_hook_turno.py",
    _NC + "\\nova_hooks_config.json",
    _NC + "\\hook_tool.bat",
    _NC + "\\hook_turno.bat",
    _NC + "\\nova_autonomia.py",
    _NC + "\\nova_verificacion.py",
    _NC + "\\nova_alcance.py",
    _CFG + "\\hooks.json",
    _CFG + "\\gemini.md",
)


def _norm(ruta: str) -> str:
    return _w(ruta)


def es_nucleo(ruta: str) -> bool:
    return _norm(ruta) in NUCLEO


def intocable(ruta: str) -> bool:
    """Lo que ni con permiso del usuario: estados de los hooks, claves, copias de seguridad y el Python de Nova."""
    r = _norm(ruta)
    return (es_hook(ruta) or r.startswith(_NC + "\\.") or bool(RE_SECRETO.search(r)) or ".clave" in r
            or any(x in PROTEGIDAS for x in r.split("\\")))  # v3.3: r ya es canonica (\\) en los 3 sistemas


def permiso_usuario(conv: str) -> bool:
    if not conv:
        return False
    t = leer_json(AUTORIZA_CODIGO, {}).get("protegido:" + conv)
    try:
        return 0 <= time.time() - float(t) <= PERMISO_MAX_S
    except (TypeError, ValueError):
        return False


def modo_de(conv: str) -> dict:
    """{'modo': charla|encargo|total, 'zonas': [...], 'total_hasta': ts} de esta conversacion."""
    try:
        e = json.loads(MODO_NOVA.read_text(encoding="utf-8")).get(conv) or {}
    except (OSError, ValueError):
        e = {}
    e.setdefault("modo", "charla")
    if e["modo"] == "total" and time.time() > float(e.get("total_hasta") or 0):
        e["modo"] = "encargo"
    if e["modo"] == "absoluto" and float(e.get("total_hasta") or 0) and time.time() > float(e["total_hasta"]):
        e["modo"] = "encargo"  # 21/12: libertad absoluta con tiempo que ya acabo (sin tiempo = toda la conversacion)
    return e


def respaldar_protegido(rutas: list[str]) -> list[str]:
    """Copia (una vez al dia por archivo) lo protegido que Nova cambia con permiso del usuario."""
    import shutil
    hechos = []
    gem = Path.home() / ".gemini"
    for ruta in rutas:
        try:
            p = Path(ruta.strip().strip('"').strip("'"))
            if not p.is_file():
                continue
            try:
                rel = p.relative_to(gem)
            except ValueError:
                rel = Path(p.name)
            destino = RESPALDOS_NOVA / time.strftime("%Y-%m-%d") / "protegido" / rel
            if destino.exists():
                continue
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, destino)
            hechos.append(str(destino))
        except (OSError, ValueError):
            pass
    return hechos


MSG_NUCLEO = ("PERMISO DEL USUARIO + CLIC: {n} es el nucleo de tus reglas (hooks o GEMINI.md). El usuario te ha dado "
              "permiso, pero este archivo lo confirma el con un clic. Copia automatica en respaldos_nova.")
MSG_PIDE_PERMISO = (" Si de verdad hace falta, pidele al usuario permiso EXPLICITO (que escriba 'te doy permiso' o "
                    "'te autorizo') y vuelve a intentarlo en ese turno.")


def respaldar(rutas: list[str]) -> list[str]:
    """Copia (una vez al dia por archivo) los archivos de sus HERRAMIENTAS antes de que Nova los cambie."""
    import shutil
    hechos = []
    hoy = RESPALDOS_NOVA / time.strftime("%Y-%m-%d")
    for ruta in rutas:
        try:
            p = Path(ruta.strip().strip('"').strip("'"))
            if not p.is_file():
                continue
            base = next((z for z in ZONAS_HERRAMIENTAS if _w(p).startswith(_w(z) + "\\")), None)
            if base is None:
                continue
            destino = hoy / base.name / p.relative_to(base)
            if destino.exists():
                continue
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, destino)
            hechos.append(str(destino))
        except (OSError, ValueError):
            pass
    return hechos


def freno_absoluto(nombre: str, args: dict) -> str:
    """21/12 (el usuario): en LIBERTAD ABSOLUTA solo frenan 4 cosas; devuelve el motivo del deny o ''. El alcance del pentest
    y su falsificacion ya se miran antes en main(). Lo demas (borrar, zona, gasto, lecturas, QA...) pasa sin preguntar."""
    ruta = ruta_de(args)
    comando = str(args.get("CommandLine") or args.get("command") or "")
    if (RE_ESCRIBIR.search(nombre) or RE_HERRAMIENTA_BORRA.search(nombre)) and ruta and es_freno(ruta):
        return (f"{Path(ruta).name} es tu ZONA BLINDADA (hooks, config o Doctor): ni en libertad absoluta la cambias tu. "
                "Si hace falta, que lo haga Claude.")
    if comando and (RE_CMD_ESCRIBE.search(comando) or RE_CMD_NUNCA_SOLO.search(comando)):
        for m in RE_RUTA_EN_CMD.finditer(comando):
            r_cmd = next(g for g in m.groups() if g)
            if es_freno(r_cmd) and not ejecuta_script_qa(comando, m.start(), r_cmd):
                return "Ese comando toca tu ZONA BLINDADA (hooks, config o Doctor): ni en libertad absoluta."
    if freno_pago(ruta, comando, args):
        return "El pago de Brave solo lo autoriza el usuario escribiendo 'autorizo el pago' (tambien en libertad absoluta)."
    if comando and RE_GIT_SUBE.search(comando):
        fuga = secretos_en_git(comando, args)
        if fuga:
            return f"GIT CON SECRETOS: {fuga}. Ni en libertad absoluta se suben claves: sacala del archivo y repite."
    return ""


# 11/11 (Claude): el codigo oficial de Nova. Nova no lo edita con sus herramientas de archivos (en el PC lo parcheaba
# "para arreglar" y dejaba restos). Si algo falla -> nova_doctor.ps1. Por terminal se sigue pudiendo EJECUTAR.
_RAIZ_NOVA = _w(Path.home() / ".gemini" / "antigravity")
# v3.2: os.sep (antes "\\" fijo: en macOS/Linux ninguna proteccion de rutas funcionaba)
CODIGO_OFICIAL = (_RAIZ_NOVA + "\\" + "scripts" + "\\", _RAIZ_NOVA + "\\" + "herramientas" + "\\")
# Copiar a mano desde Drive (en el PC Nova copio carpetas enteras saltandose el sync y dejo duplicados)
RE_COPIA_DE_DRIVE = re.compile(
    r"(?i)\b(Copy-Item|copy|xcopy|robocopy|cp|Move-Item|move|mv|Expand-Archive)\b.*"
    r"(Mi unidad|My Drive|Google Drive|\bG:[\\/])"
)
RE_ANTIGRAVITY_DRIVE = re.compile(r"(?i)[\\/](Mi unidad|My Drive)[\\/]Antigravity\b")


def copia_salta_sync(cmd: str) -> bool:
    """29/11 (Claude): la copia a mano es peligrosa si toca el Antigravity de Drive (origen del sync) o si el DESTINO
    (ultima ruta) esta en la casa de Nova (.gemini). Leer de .gemini y copiar a un proyecto de Drive es trabajo normal."""
    if RE_ANTIGRAVITY_DRIVE.search(cmd):
        return True
    rutas = [next(g for g in m.groups() if g) for m in RE_RUTA_EN_CMD.finditer(cmd)]
    return not rutas or "\\.gemini" in rutas[-1].lower().replace("/", "\\")
# pip/uv instalando en el Python de Nova o en el de Windows (las librerias de Nova las pone el Doctor)
RE_PIP_INSTALA = re.compile(r"(?i)\b(pip3?|uv\s+pip)\s+install\b|-m\s+pip\s+install\b")
# 26/11 (Claude, prueba A/B del orquestador): Nova creo el venv del proyecto en %LOCALAPPDATA%\venvs\<proyecto> (lo
# correcto: un .venv dentro de Drive tarda minutos) y este patron solo aceptaba \venv\ o \.venv\ -> deny -> la devolvio
# a Drive. Ahora vale tambien \venvs\, \env\ y una variable $venv... ; y pip sobre el Python de Nova se frena SIEMPRE,
# aunque en el comando salga un .venv.
RE_VENV_PROYECTO = re.compile(
    r"(?i)[\\/]\.?venvs?[\\/]|[\\/]\.?env[\\/]|\$venv\w*|--target\b|\bproyectos[\\/]|\bscratch[\\/]"
)
RE_PIP_EN_NOVA = re.compile(
    r"(?i)(nova_python|nova_env)[^;|&\n]*?(-m\s+pip\s+install|\bpip3?\s+install|\buv\s+pip\s+install)"
)
# 26/11: leer la salida larga de SUS propios comandos (Antigravity la guarda en brain\<conv>\.system_generated\steps\N\;
# la CLI agy ademas en ...\tasks\task-N.log para los comandos en segundo plano)
RE_SALIDA_PROPIA = re.compile(
    r"(?i)\\brain\\([\w\-]{8,})\\\.system_generated\\(steps\\\d+|tasks)\\[^\\]+$")
# 26/11 noche (D2e): el hook de turno (Ley 3) le pide apuntar la leccion -> anadir al inbox SIEMPRE vale (solo anadir)
RE_ANADE_LECCION = re.compile(r"(?i)^\s*add-content\b[^;|&`]*inbox_lecciones\.md\b[^;|&`]*$")
# 26/11 noche (D3, prueba desde Nova): en CHARLA, lanzar el director pedia clic ("fuera de su zona"); es lo que el carril
# 'proyecto' le manda hacer. Solo ESTE comando (con NOVA_PYTHON y una sola orden, sin ; | &): lanzar/resumen/estado/modelos.
# 23/12: tambien auditoria (0 tokens, no gasta cupo). Y cerrado un hueco: otra orden tras un salto de linea o dentro de
# $(...), @(...) o (...) colaba como si fuera del director. Los parentesis solo valen entre comillas ("C:\web (1)").
# Tampoco una redireccion (> >> 2> *>): pisaba archivos sin preguntar. PowerShell cierra tambien con comillas tipograficas
# (\u201c \u201d \u201e las dobles, \u2018 \u2019 \u201a \u201b las simples): por eso no se admiten dentro de las suyas.
RE_DIRECTOR_NOVA = re.compile(
    r"(?i)^(?![\s\S]*(?:[\r\n]\s*\S|[$@]\())\s*&\s*(\$env:NOVA_PYTHON|\"[^\"\u201c-\u201e]*nova_env\\scripts\\python\.exe\")\s+"
    r"\"[^\"\u201c-\u201e]*\\herramientas\\director\\"
    r"nova_director\.py\"\s+(lanzar|resumen|estado|modelos|auditoria)\b"
    r"(?:\"[^\";|&`\u201c-\u201e]*\"|'[^';|&`\u2018-\u201b]*'|[^\"';|&`()>\u2018-\u201e])*$"
    # v3.3 macOS/Linux: "<NOVA_HOME>/nova_env/bin/python" "<...>/herramientas/director/nova_director.py" lanzar ...
    r"|^(?![\s\S]*(?:[\r\n]\s*\S|[$@]\())\s*\"?[^\"\s]*nova_env/bin/python3?\"?\s+\"?[^\"\s]*/herramientas/director/"
    r"nova_director\.py\"?\s+(lanzar|resumen|estado|modelos|auditoria)\b"
    r"(?:\"[^\";|&`\u201c-\u201e]*\"|'[^';|&`\u2018-\u201b]*'|[^\"';|&`()>\u2018-\u201e])*$")
# 26/11 noche (D2a): en las llamadas del DIRECTOR, borrar dentro del proyecto o de TEMP no pregunta; esto SIGUE preguntando
RE_BORRAR_PELIGROSO = re.compile(r"(?i)\|\s*(iex|invoke-expression|sh|bash|cmd|powershell)\b|invoke-expression|\biex\b|"
                                 r"git\s+(rm|clean|reset|push|checkout)|\.\.[\\/]|format-volume|\bformat\b\s+[a-z]:")


def agente_externo(datos: dict) -> bool:
    """07/12 (el usuario): un agente externo (Claude) que usa agy como herramienta NO lleva los frenos ni avisos de Nova.
    Lo marca la variable NOVA_AGENTE_EXTERNO=1 en el proceso de agy (el hook la hereda) y solo vale en la CLI
    (transcript de .gemini\\antigravity-cli o sin transcript), nunca en la ventana de Antigravity. Queda en la
    telemetria como "externo": true para poder revisarlo."""
    if os.environ.get("NOVA_AGENTE_EXTERNO") != "1" or nova_sistema.ajuste("agente_externo", False) is not True:
        return False  # v4.0: apagado de fabrica; lo enciende el usuario en nova_hooks_config.json
    tp = str(datos.get("transcriptPath") or "").lower()
    return not tp or "antigravity-cli" in tp


def proyecto_director(datos: dict) -> Path | None:
    """26/11 noche (D2): la llamada viene del NOVA DIRECTOR (CLI agy sin ventana: nadie puede darle al clic) si el
    transcript es de la CLI (.gemini\\antigravity-cli\\brain) y el workspace tiene un director EN MARCHA
    (.director\\en_marcha.json de menos de 6 h). Devuelve la carpeta del proyecto o None."""
    tp = str(datos.get("transcriptPath") or "").lower()
    if tp and "antigravity-cli" not in tp:
        return None
    for w in datos.get("workspacePaths") or []:
        p = Path(nova_sistema.de_uri(w))
        marca = p / ".director" / "en_marcha.json"
        try:
            if marca.is_file() and time.time() - marca.stat().st_mtime < 6 * 3600:
                return p
        except OSError:
            continue
    return None


def borrado_en_proyecto(args: dict, datos: dict, proy: Path) -> bool:
    """D2a: un borrado del director es seguro si TODO lo que nombra esta dentro del proyecto o de TEMP, no es la carpeta
    del proyecto entera ni .director, y no lleva nada de RE_BORRAR_PELIGROSO. Sin rutas: solo si trabaja en el proyecto."""
    comando = str(args.get("CommandLine") or args.get("command") or "")
    if comando and RE_BORRAR_PELIGROSO.search(comando):
        return False
    raices = [_norm(str(proy))] + [_norm(t) for t in (os.environ.get("TEMP"), os.environ.get("TMP"), os.environ.get("TMPDIR")) if t]
    rutas = ([ruta_de(args)] if ruta_de(args) else []) + [
        next(g for g in m.groups() if g) for m in RE_RUTA_EN_CMD.finditer(comando)]
    rutas = [r for r in rutas if r]
    for r in rutas:
        n = _norm(r)
        if n == _norm(str(proy)) or "\\.director" in n or not any(n == z or n.startswith(z + "\\") for z in raices):
            return False
    if rutas:
        return True
    cwd = _norm(str(args.get("Cwd") or args.get("cwd") or datos.get("cwd") or ""))
    en_proy = bool(cwd) and (cwd == raices[0] or cwd.startswith(raices[0] + "\\"))
    return en_proy or _norm(str(proy)).lower() in comando.replace("/", "\\").lower()


def permiso_director(proy: Path, nombre: str, args: dict, motivo: str) -> str:
    """D2c: el "dale seguir" del usuario POR PROYECTO. <proyecto>\\.director\\permisos.json =
    {"permitir": [{"patron": "<regex sobre el comando o la ruta>", "motivo": "por que lo permitio"}]} (lo escribe Nova
    cuando el usuario dice que si). Nunca salta la zona blindada, el nucleo, las claves ni el cofre."""
    if re.search(r"(?i)blindad|nucleo|n[uú]cleo|clave|cofre|vault|secreto|pago", motivo):
        return ""
    try:
        reglas = json.loads((proy / ".director" / "permisos.json").read_text(encoding="utf-8")).get("permitir") or []
    except (OSError, ValueError):
        return ""
    texto = str(args.get("CommandLine") or args.get("command") or "") + " " + ruta_de(args)
    for r in reglas:
        try:
            if r.get("patron") and re.search(r["patron"], texto, re.IGNORECASE):
                return r["patron"]
        except re.error:
            continue
    return ""
_GEM = _w(Path.home() / ".gemini")
PROTEGIDAS_RUTAS = (
    _GEM + "\\" + "config",
)  # reglas y skills de Nova: solo las cambian Claude o el usuario
# Secretos: ni se leen ni se muestran en la nube (los scripts que los necesitan los leen solos, en local)
RE_SECRETO = re.compile(
    r"(?i)(^|[\\/])vault([\\/]|$)|(^|[\\/])\.env(\.(?!example\b|sample\b|template\b)[\w.-]+)?$|(^|[\\/])\.env(?=[\s'\"]|$)"
    r"|oauth_creds\.json|(^|[\\/])secrets?[\w.-]*\.json|credentials[\w.-]*\.json|\.pem$|\.p12$|\.pfx$|id_rsa|id_ed25519"
    r"|(^|[\\/])[\w.-]*\.env$"
)
RE_CMD_SECRETO = re.compile(
    r"(?i)(vault[\\/]|oauth_creds\.json|secrets?[\w.-]*\.json|credentials[\w.-]*\.json|\.pem\b|id_rsa|id_ed25519"
    r"|[\\/ '\"]\.env(?!\.example|\.sample|\.template)\b|[\w-]+\.env\b)"
)
RE_CMD_ESCRIBE = re.compile(
    r"(?i)(^|[\s;|&('\"`{])(Set-Content|Add-Content|Out-File|New-Item|Copy-Item|Move-Item|Remove-Item|Rename-Item|copy|xcopy|"
    r"robocopy|move|ren|del|erase|rm|mv|cp|mkdir|md|tee|sed\s+-i)\b|>{1,2}"
)
MARCA_PROTEGIDO = ".nova_protegido"
# 12/11 (Claude): Nova escribio la clave de Gamma a mano en scripts de scratch. Las claves SOLO viven en el cofre
# LOCAL de cada equipo (claves.env + variables de usuario; ventana: guardian_claves.py) y el codigo las lee en local
# (os.environ.get("NOMBRE") o nova_claves.clave("NOMBRE")). Formas conocidas:
RE_CLAVE_API = re.compile(
    r"\bsk-(?:gamma-|ant-|proj-)?[A-Za-z0-9_-]{20,}"  # Gamma, Anthropic, OpenAI
    r"|\bsk_[a-f0-9]{32,}"  # ElevenLabs
    r"|\bAIza[0-9A-Za-z_-]{30,}"  # Google / Gemini
    r"|\b(?:ghp|gho|ghs|ghu)_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{40,}"  # GitHub
    r"|\bxox[abprs]-[A-Za-z0-9-]{20,}"  # Slack
    r"|\bAKIA[0-9A-Z]{16}\b"  # AWS
    r"|\bre_[A-Za-z0-9]{8,}_[A-Za-z0-9]{16,}"  # Resend
    r"|\bsb_(?:secret|publishable)_[A-Za-z0-9_-]{20,}"  # Supabase
    r"|\beyJ[A-Za-z0-9_-]{15,}\.eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}"  # JWT (service_role de Supabase...)
    r"|\b(?:hf|gsk|pk_live|sk_live|rk_live)_[A-Za-z0-9]{20,}"  # HuggingFace, Groq, Stripe
    r"|(?i:\b(?:api[_-]?key|apikey|secret|token|password|passwd|clave)\b[\"']?\s*[:=]\s*[\"'][A-Za-z0-9_\-./+=]{24,}[\"'])"
)
MSG_CLAVE = (
    "Las CLAVES DE API no se escriben en codigo, comandos ni documentos: viven SOLO en el cofre "
    "(<NOVA_HOME>/config/secrets.env), que rellena el usuario en su ventana de claves. En el codigo leela en local: "
    'os.environ.get("NOMBRE_API_KEY") o el cofre. Si falta o hay que cambiar una clave, pideselo a tu bot: '
    "<PYTHON> antigravity/scripts/nova_bot.py claves --servicio NOMBRE (abre la ventana al usuario); no la pegues tu."
)


def textos_nuevos(args: dict) -> list:
    """Solo el texto NUEVO que se va a escribir (contenido o reemplazos), sin el texto viejo a sustituir."""
    textos = []
    for k in CLAVES_TEXTO:
        v = args.get(k)
        for item in v if isinstance(v, list) else [v]:
            if isinstance(item, dict):
                textos += [
                    x
                    for c, x in item.items()
                    if isinstance(x, str)
                    and re.search(r"(?i)replace|new|nuevo|content$", c)
                    and not re.search(r"(?i)target|old|viejo", c)
                ]
            elif isinstance(item, str):
                textos.append(item)
    return textos


def lleva_clave(nombre: str, args: dict, comando: str) -> bool:
    if comando and RE_CLAVE_API.search(comando):
        return True
    if not RE_ESCRIBIR.search(nombre):
        return False
    # solo el texto NUEVO: quitar una clave vieja de un script si se deja
    return any(RE_CLAVE_API.search(t) for t in textos_nuevos(args))


# 14/12 (Claude, OK del usuario): un .env.example / .env.sample / .env.template SI se puede escribir, pero solo con nombres
# de variables y valores vacios o de ejemplo evidentes. Ante la duda, bloquea (False). Los .env reales siguen denegados.
RE_ENV_EJEMPLO_NOMBRE = re.compile(r"(?i)^\.env\.(example|sample|template)$")
RE_ENV_LINEA = re.compile(r"^(?:export\s+)?[A-Za-z_][A-Za-z0-9_.]*\s*=\s*(.*)$")
RE_ENV_PLACEHOLDER = re.compile(
    r"(?i)(changeme|change[_-]?me|replace[_-]?me|x{3,}|\*{3,}|\.{3,}|\btu[_-]|\byour[_-]|\bmi[_-](clave|key|token)|"
    r"example|ejemplo|placeholder|dummy|\bfake\b|aqu[ií]|\bhere\b|insert[_-]|pon[_-])")
RE_ENV_BENIGNO = re.compile(r"(?i)^(true|false|yes|no|on|off|null|none|development|production|staging|test|debug|info|"
                            r"warn|warning|error|localhost|utf-?8)$")
RE_ENV_URL = re.compile(r"(?i)^[a-z][a-z0-9+.-]*://([^/?#]*)")


def _entropia(s: str) -> float:
    import math
    if not s:
        return 0.0
    return -sum((s.count(c) / len(s)) * math.log2(s.count(c) / len(s)) for c in set(s))


def _parece_real(v: str) -> bool:
    return len(v) >= 16 and bool(re.search(r"[A-Za-z]", v)) and bool(re.search(r"\d", v)) and _entropia(v) >= 3.3


def _valor_env_limpio(v: str) -> bool:
    v = v.strip()
    if v[:1] in ("'", '"'):  # entre comillas: lo de dentro (el comentario va fuera)
        m = re.match(r"^(['\"])(.*?)\1\s*(#.*)?$", v)
        if not m:
            return False
        v = m.group(2).strip()
    else:
        v = re.sub(r"\s+#.*$", "", v).strip()
    if v == "" or re.fullmatch(r"<[^<>]+>", v) or re.fullmatch(r"\$\{[^}]*\}", v):
        return True
    if RE_CLAVE_API.search(v):
        return False
    if re.fullmatch(r"\d{1,5}", v) or RE_ENV_BENIGNO.match(v):
        return True
    mu = RE_ENV_URL.match(v)
    if mu:
        autoridad = mu.group(1)
        if "@" in autoridad:
            return False  # URL con credenciales
        host = re.sub(r":\d+$", "", autoridad.lower())
        return host in ("localhost", "127.0.0.1", "[::1]", "example.com", "example.org", "www.example.com") \
            or host.endswith(".example.com") or (bool(RE_ENV_PLACEHOLDER.search(v)) and not _parece_real(v))
    return bool(RE_ENV_PLACEHOLDER.search(v)) and not _parece_real(v)


def env_ejemplo_limpio(texto: str) -> bool:
    """True si el texto es un .env de ejemplo: comentarios, lineas vacias y NOMBRE= con valor vacio o de ejemplo."""
    if not isinstance(texto, str) or RE_CLAVE_API.search(texto):
        return False
    for linea in texto.splitlines():
        s = linea.strip()
        if not s or s.startswith("#"):
            continue
        m = RE_ENV_LINEA.match(s)
        if not m or not _valor_env_limpio(m.group(1)):
            return False
    return True


def _python_del_equipo() -> str:
    """11/11 (Claude): el Python de ESTE equipo (laptop 3.14, PC 3.13/3.11). Antes la ruta de la laptop iba a mano y en
    el PC el hook mandaba a Nova a un python.exe que no existe. Mismo orden que scripts\\nova_python.ps1."""
    import os

    la = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    propio = Path.home() / ".gemini" / "nova_env"
    cands = (
        [str(propio / "Scripts" / "python.exe"), str(propio / "bin" / "python3"), str(propio / "bin" / "python")]
        if (propio / ".huella_nova").is_file() or (propio / "bin" / "python").is_file()
        else []
    )
    cands += [os.environ.get("NOVA_PYTHON", "")]
    cands += [
        str(la / "Python" / f"pythoncore-{v}-64" / "python.exe")
        for v in ("3.14", "3.13", "3.12")
    ]
    cands += [
        str(la / "Programs" / "Python" / f"Python{v}" / "python.exe")
        for v in ("314", "313", "312")
    ]
    cands += [f"C:\\Python{v}\\python.exe" for v in ("314", "313", "312", "311")]
    for c in cands:
        if c and Path(c).is_file():
            return c
    exe = Path(sys.executable)  # el Python que corre este hook (pythonw -> python)
    return (
        str(exe.with_name("python.exe"))
        if exe.with_name("python.exe").is_file()
        else str(exe)
    )


PYTHON_NOVA = _python_del_equipo()
# "python x.py", "py -3 ...", "cmd /c python ...", "& python ..." (no cuenta si ya va con ruta: ...\python.exe)
# ruta de un programa (.exe/.ps1/.bat/.cmd/.py) CON espacios y SIN comillas al empezar el comando (o tras ; | &&)
# (el espacio tiene que estar DENTRO de una carpeta, "...\Ana Maria\...", no entre el programa y sus argumentos)
RE_RUTA_ESPACIO_SIN_COMILLAS = re.compile(
    r"(?i)(^|[;|]\s*|&&\s*)[a-z]:\\(?:[^\"'\\\r\n;|]+\\)*?[^\"'\\\r\n;|]* [^\"'\\\r\n;|]*\\"
    r"(?:[^\"'\\\r\n;|]+\\)*[^\"'\\\s;|]+\.(exe|ps1|bat|cmd|py)\b"
)
RE_PYTHON_ATAJO = re.compile(
    r"(?i)(^|[;&|(]|\bcmd(\.exe)?\s+/[ck]\s+\"?)\s*(python3?|py)(\.exe)?(?=\s|$)"
)
# 19/12 (Claude, ARREGLO 6; caso real 13:52:28, conv 7eb438f9): un subagente ejecuto `& "C:\...\AppData\Local\Python\bin\python.exe"
# -m pytest -q` y paso (el freno de arriba solo pilla `python`/`py` a secas). Un python/py/pythonw CON RUTA que se ejecuta como
# programa y NO es el de nova_env, el NOVA_PYTHON, ni el de un venv del propio proyecto se deniega igual.
_EXE_PY = r"(?:pythonw?\d*(?:\.\d+)?|py)\.exe"
RE_PY_RUTA_EJECUTADA = re.compile(
    r"(?i)(?:^|[;&|(]|\bcmd(?:\.exe)?\s+/[ck]\s+\"?|\bstart-process\s+(?:-filepath\s+)?)\s*&?\s*"
    r"(?:\"([^\"\r\n]*[\\/]" + _EXE_PY + r")\"|'([^'\r\n]*[\\/]" + _EXE_PY + r")'|([^\s\"'|;&()]*[\\/]" + _EXE_PY + r"))(?=\s|$|[;&|)])"
)
RE_PY_VENV_OK = re.compile(r"(?i)[\\/]\.?(?:venvs?|envs?)[\\/]")


def python_con_ruta_ajeno(cmd: str) -> str:
    """Devuelve la ruta del primer python/py/pythonw con ruta que se EJECUTA y no es el de Nova ni un venv de proyecto
    ('' si todo bien). Vale: nova_env (.gemini\\nova_env), PYTHON_NOVA y rutas con \\venv\\, \\.venv\\, \\env\\ o \\envs\\
    (el venv del propio proyecto o de %LOCALAPPDATA%\\venvs)."""
    nova = os.path.normcase(os.path.normpath(PYTHON_NOVA)) if PYTHON_NOVA else ""
    for m in RE_PY_RUTA_EJECUTADA.finditer(cmd or ""):
        ruta = next((g for g in m.groups() if g), "")
        norm = os.path.normcase(os.path.normpath(ruta.replace("/", "\\")))
        if not ruta or norm == nova or "\\.gemini\\nova_env\\" in norm or "nova_python" in norm:
            continue
        if RE_PY_VENV_OK.search(ruta) or re.search(r"(?i)\$venv\w*", ruta):
            continue
        return ruta
    return ""


RAMAS_PRINCIPALES = {"main", "master", "production", "prod", "produccion", "release"}


def rama_git(p: Path) -> tuple[str, Path | None]:
    """(rama actual, carpeta del repo) si p esta dentro de un repo git; ("", None) si no. Solo lee .git\\HEAD."""
    try:
        d = p if p.is_dir() else p.parent
        for carpeta in [d, *d.parents]:
            g = carpeta / ".git"
            if g.is_file():  # worktree o submodulo: "gitdir: <ruta>"
                destino = Path(g.read_text(encoding="utf-8").split(":", 1)[1].strip())
                g = destino if destino.is_absolute() else (carpeta / destino)
            if (g / "HEAD").is_file():
                head = (g / "HEAD").read_text(encoding="utf-8").strip()
                return (
                    head.rsplit("/", 1)[-1] if head.startswith("ref:") else "(detached)"
                ), carpeta
            if carpeta == carpeta.parent:
                break
    except (OSError, IndexError):
        pass
    return "", None


def ramas_ajenas(repo: Path) -> list[str]:
    """17/11 (Claude, regla del usuario: "Nova puede subir y modificar main de mi GitHub; solo tiene prohibido hacer
    cambios directos cuando hay ramas de otras personas"). Ramas del remoto cuyo ultimo cambio es de OTRA persona
    (autor distinto de tu user.email/user.name de git y que no son ramas nova/...). Lista vacia = repo tuyo."""
    import subprocess
    try:
        def git(*a):
            return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, timeout=4,
                                  encoding="utf-8", errors="replace").stdout
        yo = {git("config", "user.email").strip().lower(), git("config", "user.name").strip().lower()} - {""}
        ajenas = []
        for linea in git("for-each-ref", "--format=%(refname:short)\t%(authoremail)\t%(authorname)",
                         "refs/remotes").splitlines():
            partes = linea.split("\t")
            if len(partes) < 3 or partes[0].endswith("/HEAD"):
                continue
            rama, correo, nombre = partes[0], partes[1].strip("<>").lower(), partes[2].strip().lower()
            if rama.split("/", 1)[-1].startswith("nova/") or rama.split("/", 1)[-1] in RAMAS_PRINCIPALES:
                continue
            if yo and correo not in yo and nombre not in yo:
                ajenas.append(rama)
        return ajenas
    except Exception:
        return []  # sin git o sin remoto: no hay ramas de otros que proteger


RE_GIT_SUBE = re.compile(r"(?i)\bgit\b[^;|&]*\b(commit|push)\b")
RE_ENV_ARCHIVO = re.compile(r"(?i)(^|[\\/])\.env(\.(?!example\b|sample\b|template\b)[\w.-]+)?$|(^|[\\/])[\w.-]+\.env$|"
                            r"(^|[\\/])(secrets?|credentials)[\w.-]*\.json$|\.(pem|p12|pfx)$|id_rsa|id_ed25519")


def secretos_en_git(comando: str, args: dict) -> str:
    """Que se va a subir con este git commit/push y si lleva claves o archivos de secretos. '' si esta limpio."""
    import subprocess
    m = RE_GIT_C.search(comando)
    carpeta = (m and next(g for g in m.groups()[1:] if g)) or str(args.get("Cwd") or args.get("cwd") or "")
    if not carpeta:
        return ""

    def git(*a):
        try:
            return subprocess.run(["git", "-C", carpeta, *a], capture_output=True, text=True, timeout=6,
                                  encoding="utf-8", errors="replace").stdout
        except Exception:
            return ""
    if re.search(r"(?i)\bpush\b", comando):
        rango = "@{u}..HEAD" if git("rev-parse", "--abbrev-ref", "@{u}").strip() else "HEAD"
        archivos = git("diff", "--name-only", rango) if rango != "HEAD" else git("ls-files")
        cambios = git("diff", rango) if rango != "HEAD" else ""
    else:
        todos = re.search(r"(?i)\bcommit\b[^;|&]*\s-[a-z]*a", comando)  # git commit -a / -am
        archivos = git("diff", "--name-only") + git("diff", "--cached", "--name-only") if todos else \
            git("diff", "--cached", "--name-only")
        cambios = (git("diff") if todos else "") + git("diff", "--cached")
    for f in archivos.splitlines():
        if RE_ENV_ARCHIVO.search(f.strip()):
            return f"el archivo {f.strip()} (guarda claves)"
    nuevas = "\n".join(l[1:] for l in cambios.splitlines() if l.startswith("+") and not l.startswith("+++"))
    if RE_CLAVE_API.search(nuevas):
        return "una clave de API dentro de los cambios"
    return ""


RAMAS_INTEGRACION = RAMAS_PRINCIPALES | {"develop", "development", "dev", "staging", "integration", "integracion"}
RE_GIT_PUSH = re.compile(r"(?i)\bgit\b[^;|&]*\bpush\b([^;|&]*)")
RE_CD = re.compile(r"(?i)(?:^|[;&|(]|\n)\s*(cd|chdir|set-location|sl|pushd|push-location)\s+(\"([^\"]+)\"|'([^']+)'|([^\s;&|]+))")
OPCIONES_PUSH_PROHIBIDAS = {"--all", "--mirror", "--tags", "--follow-tags", "--delete", "-d", "--prune", "--force", "-f",
                            "--force-with-lease", "--force-if-includes"}


def freno_trabajo(comando: str, args: dict) -> str:
    """v3.4 (el usuario: "en el curro me dan UNA rama; la principal la tienen bloqueada"). SOLO en repos cuyo
    AGENTS.md dice **Tipo:** trabajo (en los repos del usuario NO hay reglas de ramas: decision del 17/11). Ahi Nova
    no sube a ramas de integracion (main, develop...), no sube sus ramas locales nova/... y, si el AGENTS.md trae
    **Rama asignada:**, no sube a ninguna otra. Devuelve el motivo o '' si puede."""
    m = RE_GIT_PUSH.search(comando)
    if not m:
        return ""
    cwd = str(args.get("Cwd") or args.get("cwd") or "")
    mc = RE_GIT_C.search(comando)
    carpeta = mc and next(g for g in mc.groups()[1:] if g)
    if not carpeta:  # v3.4: 'cd "<repo>"; git push ...' se autoaprobaba (solo se miraba -C y Cwd)
        cds = list(RE_CD.finditer(comando[:m.start()]))
        carpeta = cds and next(g for g in cds[-1].groups()[2:] if g)
    carpeta = carpeta or cwd
    if not carpeta:
        return ""
    p = Path(carpeta)
    if not p.is_absolute() and cwd:
        p = Path(cwd) / p
    rama, repo = rama_git(p)
    if not repo:
        return ""
    try:
        agents = (repo / "AGENTS.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    if not re.search(r"(?im)^\W*tipo\W*:?\W*trabajo\b", agents):
        return ""
    a = re.search(r"(?im)^\W*rama asignada\W*:?\W*`?([\w./-]+)", agents)
    asignada = a.group(1) if a else ""
    # rama_git() corta por la ultima barra (feature/login -> login): aqui hace falta el nombre COMPLETO
    try:
        import subprocess
        rama = subprocess.run(["git", "-C", str(repo), "symbolic-ref", "--short", "HEAD"], capture_output=True,
                              text=True, timeout=4, encoding="utf-8", errors="replace").stdout.strip() or rama
    except Exception:
        pass
    # v3.4: --all/--mirror subian TODAS las ramas (nova/... y la principal); --tags, --delete y forzar
    # (+refspec, -f, --force...) tambien tocan lo de la empresa. En trabajo, nunca.
    opciones = [t.split("=", 1)[0] for t in m.group(1).split() if t.startswith("-")]
    malas = [o for o in opciones if o in OPCIONES_PUSH_PROHIBIDAS]
    if malas:
        return (f"PROYECTO DE TRABAJO: '{malas[0]}' no se usa aqui (sube o borra mas que tu rama). Sube solo la rama "
                f"asignada{(' ' + repr(asignada)) if asignada else ''}: git push origin <rama>.")
    trozos = [t.strip("'\"") for t in m.group(1).split() if not t.startswith("-")]
    if any(t.startswith("+") for t in trozos[1:]):
        return "PROYECTO DE TRABAJO: '+rama' FUERZA la subida (reescribe la historia de la empresa). Sin forzar."
    destinos = [t.split(":", 1)[-1].removeprefix("refs/heads/") for t in trozos[1:]] or [rama]
    for d in destinos:
        d = rama if d.upper() == "HEAD" else d
        if d.lower() in RAMAS_INTEGRACION or d.lower().startswith("nova/") or (asignada and d != asignada):
            return (f"PROYECTO DE TRABAJO: no se sube a '{d}'. "
                    + (f"Solo se sube la rama asignada '{asignada}'. " if asignada else "")
                    + "Las ramas de integracion (main, develop...) son de la empresa y tus ramas nova/... son LOCALES: "
                    "el usuario revisa tu diff y lo pasa el a su rama.")
    return ""


# 02/12 (Claude, a pedido del usuario): PUERTA DE AUDITORIA antes de publicar (git push o despliegue).
SEGURIDAD_SALIDA = Path.home() / ".gemini" / "antigravity" / "documentos_generados" / "seguridad"
# 08/12 (T-89): trabajo vivo en Drive. nova_seguridad.py deja el paquete en <documentos>\seguridad (Drive si esta
# montado); se mira ahi Y en la carpeta local vieja (equipo sin migrar).
SEGURIDAD_SALIDAS = (SEGURIDAD_SALIDA,)
SEGURIDAD_SCRIPT = Path.home() / ".gemini" / "antigravity" / "herramientas" / "seguridad" / "nova_seguridad.py"
AUDITORIA_DIAS = 7
_ANTES_CMD = r"(?:^|[;&|(\n])\s*(?:npx\s+(?:-y\s+|--yes\s+)?|pnpm\s+(?:dlx|exec)\s+|yarn\s+|bunx\s+|&\s*)?"
RE_GIT_PUSH_REAL = re.compile(r"(?i)(?:^|[;&|(\n])\s*git(?:\s+-C\s+(?:\"[^\"]*\"|'[^']*'|\S+)|\s+-c\s+\S+)*\s+push\b")
RE_DESPLIEGUE = re.compile(
    r"(?i)" + _ANTES_CMD + r"(?:vercel(?:\.cmd)?(?:\s+deploy)?\b[^;|&\n]*--prod(?:uction)?\b"
    r"|netlify(?:\.cmd)?\s+deploy\b[^;|&\n]*--prod\b"
    r"|firebase(?:\.cmd)?\s+deploy\b"
    r"|wrangler(?:\.cmd)?\s+(?:pages\s+)?deploy\b"
    r"|(?:fly|flyctl)\s+deploy\b"
    r"|railway(?:\.cmd)?\s+up\b"
    r"|supabase(?:\.cmd)?\s+db\s+push\b"
    # 02/12 (Claude): despliegue escondido tras un script de package.json (npm run deploy, pnpm release...)
    r"|(?:npm|pnpm|yarn|bun)(?:\.cmd)?\s+(?:run\s+)?(?:deploy|release|publish)(?::prod\w*)?\b)")
# 06/12 (auditoria): nombre propio; antes se llamaba EXT_CODIGO y la redefinicion de mas abajo (28 extensiones, con
# .html/.css) la pisaba, asi que una web estatica activaba la puerta de auditoria.
EXT_CODIGO_AUDITORIA = {".py", ".js", ".ts", ".php"}
MARCAS_CODIGO = ("package.json", "requirements.txt", "pyproject.toml")


def tiene_codigo(raiz: Path) -> bool:
    """02/12: el repo tiene codigo si hay package.json/requirements.txt/pyproject.toml o archivos .py/.js/.ts/.php en la
    raiz o en src/. Un repo de solo documentos o de una web estatica sin scripts no frena el push."""
    try:
        if any((raiz / m).is_file() for m in MARCAS_CODIGO):
            return True
        for d in (raiz, raiz / "src"):
            if d.is_dir() and any(f.suffix.lower() in EXT_CODIGO_AUDITORIA for f in d.iterdir() if f.is_file()):
                return True
    except OSError:
        pass
    return False


def auditoria_reciente(carpeta: Path) -> bool:
    """02/12: hay un PAQUETE.md de este proyecto de los ultimos 7 dias. nova_seguridad.py lo deja en
    antigravity\\documentos_generados\\seguridad\\<carpeta>_<AAAAMMDD_HHMM>\\PAQUETE.md (carpeta = nombre de la raiz)."""
    import datetime as _dt
    patron = re.compile(rf"(?i)^{re.escape(carpeta.name)}_(\d{{8}})_(\d{{4}})$")
    try:
        for d in (x for base in SEGURIDAD_SALIDAS if base.is_dir() for x in base.iterdir()):
            m = patron.match(d.name)
            paquete = d / "PAQUETE.md"
            if not m or not paquete.is_file():
                continue
            try:
                cuando = _dt.datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M").timestamp()
            except ValueError:
                cuando = paquete.stat().st_mtime
            if time.time() - cuando <= AUDITORIA_DIAS * 86400:
                return True
    except OSError:
        pass
    return False


# 02/12 (Claude, a pedido del usuario): NIVELES de auditoria 0-5. El proyecto declara su nivel en AGENTS.md
# (`**Seguridad:** nivel 4`); sin declaracion = 2. La auditoria reciente debe cubrir ese nivel y su VERIFICACION.md
# no puede tener ningun [PENDIENTE]. Auditorias antiguas sin linea `Nivel exigido:` cuentan como nivel 1.
NIVEL_SIN_DECLARAR = 2
RE_NIVEL_AGENTS = re.compile(r"(?i)seguridad\s*:?\s*\**\s*:?\s*nivel\s*([0-5])\b")
RE_NIVEL_PAQUETE = re.compile(r"(?im)^\s*Nivel exigido:\s*([0-5])\b")


def nivel_exigido_proyecto(raiz: Path) -> int:
    import unicodedata
    try:
        txt = (raiz / "AGENTS.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return NIVEL_SIN_DECLARAR
    txt = "".join(c for c in unicodedata.normalize("NFD", txt) if unicodedata.category(c) != "Mn")
    m = RE_NIVEL_AGENTS.search(txt)
    return int(m.group(1)) if m else NIVEL_SIN_DECLARAR


def problemas_auditoria(d: Path, exigido: int) -> list[str]:
    """Que le falta a la carpeta de auditoria d para cubrir el nivel exigido (lista vacia = vale)."""
    try:
        m = RE_NIVEL_PAQUETE.search((d / "PAQUETE.md").read_text(encoding="utf-8", errors="replace"))
    except OSError:
        m = None
    hecho = int(m.group(1)) if m else 1
    problemas = []
    if hecho < exigido:
        problemas.append(f"auditoria de nivel {hecho} pero el proyecto exige {exigido}")
    ver = d / "VERIFICACION.md"
    try:
        pend = ver.read_text(encoding="utf-8", errors="replace").count("[PENDIENTE]")
    except OSError:
        problemas.append("falta VERIFICACION.md en la carpeta de la auditoria")
    else:
        if pend:
            problemas.append(f"VERIFICACION.md con {pend} [PENDIENTE] sin resolver")
    return problemas


def auditoria_estado(carpeta: Path) -> tuple[bool, str]:
    """(hay_auditoria_reciente, problema). problema == '' => se puede publicar. Si hay varias recientes vale cualquiera
    completa; si ninguna lo esta se cuenta el problema de la mas nueva."""
    import datetime as _dt
    patron = re.compile(rf"(?i)^{re.escape(carpeta.name)}_(\d{{8}})_(\d{{4}})$")
    recientes = []
    try:
        for d in (x for base in SEGURIDAD_SALIDAS if base.is_dir() for x in base.iterdir()):
            m = patron.match(d.name)
            paquete = d / "PAQUETE.md"
            if not m or not paquete.is_file():
                continue
            try:
                cuando = _dt.datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M").timestamp()
            except ValueError:
                cuando = paquete.stat().st_mtime
            if time.time() - cuando <= AUDITORIA_DIAS * 86400:
                recientes.append((cuando, d))
    except OSError:
        pass
    if not recientes:
        return False, ""
    exigido = nivel_exigido_proyecto(carpeta)
    recientes.sort(key=lambda x: x[0], reverse=True)
    primero = None
    for _, d in recientes:
        pr = problemas_auditoria(d, exigido)
        if not pr:
            return True, ""
        primero = primero or (d, pr)
    return True, f"{primero[0].name}: " + "; ".join(primero[1])


def _carpeta_antes_de(comando: str, args: dict, pos: int, con_git_c: bool) -> Path | None:
    """Carpeta donde corre el comando que empieza en pos: git -C, `cd "<ruta>";` anterior, --cwd o el Cwd de la herramienta."""
    cwd = str(args.get("Cwd") or args.get("cwd") or "")
    carpeta = ""
    if con_git_c:
        mc = RE_GIT_C.search(comando)
        carpeta = (mc and next(g for g in mc.groups()[1:] if g)) or ""
    if not carpeta:
        cds = list(RE_CD.finditer(comando[:pos]))
        carpeta = (cds and next(g for g in cds[-1].groups()[2:] if g)) or ""
    if not carpeta:
        mw = re.search(r"(?i)--cwd[ =](\"[^\"]+\"|'[^']+'|\S+)", comando[pos:])
        carpeta = mw.group(1).strip("'\"") if mw else ""
    carpeta = carpeta or cwd
    if not carpeta:
        return None
    p = Path(carpeta)
    if not p.is_absolute() and cwd:
        p = Path(cwd) / p
    return p


def puerta_auditoria(comando: str, args: dict) -> str:
    """02/12 (Claude, a pedido del usuario): antes de PUBLICAR (git push o despliegues a produccion) tiene que haber una
    auditoria reciente (nova_seguridad.py, ultimos 7 dias) del proyecto. Devuelve el mensaje de force_ask o ''.
    git push: raiz = repo git; si no tiene codigo (ni package.json, requirements.txt, pyproject.toml, .py/.js/.ts/.php
    en la raiz o src/) no se frena. Despliegue: raiz = carpeta del comando (cd / --cwd / Cwd), con o sin git."""
    mp = RE_GIT_PUSH_REAL.search(comando)
    md = RE_DESPLIEGUE.search(comando)
    if not mp and not md:
        return ""
    raiz = None
    if mp:
        p = _carpeta_antes_de(comando, args, mp.start(), True)
        _, repo = rama_git(p) if p else ("", None)
        if not repo or not tiene_codigo(repo):
            mp = None
        else:
            raiz = repo
    if md and not raiz:
        p = _carpeta_antes_de(comando, args, md.start(), False)
        if p is None:
            return ("PUBLICAR SIN AUDITORIA: no se sabe de que carpeta es este despliegue. Entra con cd a la carpeta del "
                    "proyecto y pasa antes la auditoria (skill gemini-owasp-sentinel). Si el usuario quiere publicar "
                    "igual, que lo apruebe el.")
        _, repo = rama_git(p)
        raiz = repo or (p if p.is_dir() else p.parent)
    if not raiz or not (mp or md):
        return ""
    hay, problema = auditoria_estado(raiz)
    if hay and not problema:
        return ""
    if hay:
        return (f"PUBLICAR CON AUDITORIA INCOMPLETA ({problema}). Nivel que exige '{raiz.name}': "
                f"{nivel_exigido_proyecto(raiz)}. Pasa nova_seguridad.py con --nivel y rellena el VERIFICACION.md "
                f"(skill gemini-owasp-sentinel). Si el usuario quiere publicar igual, que lo apruebe el.")
    return (f"PUBLICAR SIN AUDITORIA: pasa antes & \"{PYTHON_NOVA}\" \"{SEGURIDAD_SCRIPT}\" \"{raiz}\" y verifica sus "
            f"candidatos (skill gemini-owasp-sentinel). No hay un PAQUETE.md de '{raiz.name}' de los ultimos "
            f"{AUDITORIA_DIAS} dias. Si el usuario quiere publicar igual, que lo apruebe el.")


# 14/12 (Claude, QA fase 2): PUERTA DE QA NIVEL 2. Antes de publicar en una rama COMPARTIDA (git push a main/master/develop/
# release/... o gh pr create) de un PROYECTO REAL, cada parte del qa.json tocada por la rama debe tener sello de QA nivel 2
# OK (antigravity\herramientas\qa\nivel2.py). POR TAMANO (15/12, F2): solo en proyectos M o L; "qa_puerta_n2": false la apaga, true la pone en todo proyecto real.
RE_GH_PR_CREATE = re.compile(r"(?i)(?:^|[;&|(\n])\s*gh(?:\s+(?:-R|--repo)\s+\S+)?\s+pr\s+create\b")
RAMAS_COMPARTIDAS_DEF = ("main", "master", "develop", "dev", "staging", "produccion", "production")
_N2_MOD = None


def _cargar_nivel2():
    """nivel2.py por ruta (no esta en sys.path). Perezoso: solo se importa cuando la puerta de verdad actua."""
    global _N2_MOD
    if _N2_MOD is None:
        import importlib.util

        ruta = AQUI.parent / "antigravity" / "herramientas" / "qa" / "nivel2.py"
        spec = importlib.util.spec_from_file_location("nova_nivel2_hook", ruta)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _N2_MOD = mod
    return _N2_MOD


def _git_qa(repo: Path, *a) -> tuple[int, str]:
    import subprocess

    r = subprocess.run(["git", "-C", str(repo), "-c", "core.quotepath=off", *a], capture_output=True, text=True,
                       timeout=4, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout


def _destinos_push(comando: str, pos: int, rama_actual: str) -> list[str]:
    """Ramas destino de un git push: refspec `src:dst` -> dst; `<remoto> <rama>` -> rama; sin refspec -> la actual."""
    resto = re.split(r"[;|&\n]", comando[pos:], maxsplit=1)[0]
    pos_args = [t.strip("'\"") for t in resto.split() if not t.startswith("-")]
    refs = pos_args[1:]  # el primero es el remoto
    if not refs:
        return [rama_actual]
    out = []
    for r in refs:
        dst = r.lstrip("+").rsplit(":", 1)[-1]
        dst = dst[len("refs/heads/"):] if dst.startswith("refs/heads/") else dst
        out.append(rama_actual if dst in ("", "HEAD") else dst)
    return out


def _es_rama_compartida(rama: str, cfg: dict) -> bool:
    lista = cfg.get("qa_ramas_compartidas")
    nombres = [str(x) for x in lista] if isinstance(lista, list) else list(RAMAS_COMPARTIDAS_DEF)
    return rama in nombres or rama.startswith("release/")


def _base_del_pr(comando: str, pos: int, repo: Path) -> str:
    resto = re.split(r"[;|&\n]", comando[pos:], maxsplit=1)[0]
    m = re.search(r"(?:--base|-B)(?:\s+|=)(\"[^\"]+\"|'[^']+'|\S+)", resto)
    if m:
        return m.group(1).strip("'\"")
    rc, out = _git_qa(repo, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
    if rc == 0 and out.strip().startswith("origin/"):
        return out.strip()[len("origin/"):]
    for b in ("main", "master"):
        if _git_qa(repo, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{b}")[0] == 0 \
                or _git_qa(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{b}")[0] == 0:
            return b
    return "main"


def _archivos_a_publicar(repo: Path, destino: str) -> list[str]:
    """Rutas absolutas de lo que cambia la rama frente a origin/<destino> (o origin/HEAD si es rama nueva; o el ultimo commit)."""
    for ref in (f"origin/{destino}", "origin/HEAD"):
        if _git_qa(repo, "rev-parse", "--verify", "--quiet", f"refs/remotes/{ref}")[0] == 0:
            rc, out = _git_qa(repo, "diff", "--name-only", f"{ref}...HEAD")
            break
    else:
        rc, out = _git_qa(repo, "show", "--name-only", "--pretty=format:", "HEAD")
    if rc != 0:
        raise RuntimeError("git diff fallo")
    return [str(repo / n.strip()) for n in out.splitlines() if n.strip()]


def _proyecto_m_o_l(raiz) -> bool:
    """15/12 (Claude, F2): True si el proyecto tiene tamano M o L en su qa.json (nova_tamano.exige). Sin decidir, S o
    cualquier fallo al leerlo = False (libre: nunca se frena por un error de lectura)."""
    try:
        import nova_tamano

        return bool(nova_tamano.exige(raiz, "M"))
    except Exception:
        return False


def puerta_qa_n2(comando: str, args: dict) -> str:
    """14/12 (Claude, QA fase 2): mensaje de force_ask si se publica en una rama compartida de un proyecto real con partes
    del qa.json sin sello de QA nivel 2 OK; '' si no aplica. Nunca rompe el hook (una excepcion -> '' y queda en telemetria)."""
    try:
        mp, mg = RE_GIT_PUSH_REAL.search(comando), RE_GH_PR_CREATE.search(comando)
        if not mp and not mg:
            return ""
        cfg = leer_json(CONFIG, {})
        # 15/12 (Claude, F2): False = apagada del todo (interruptor de emergencia); True = en TODO proyecto real (como antes);
        # cualquier otra cosa o ausente ("tamano") = solo en proyectos M o L (nova_tamano.exige), sin decidir/S = libre.
        if not isinstance(cfg, dict) or cfg.get("qa_puerta_n2") is False:
            return ""
        m = mp if mp and (not mg or mp.start() <= mg.start()) else mg
        p = _carpeta_antes_de(comando, args, m.start(), m is mp)
        actual, repo = rama_git(p) if p else ("", None)
        if not repo:
            return ""
        raiz = proyecto_real_de(str(repo))
        if not raiz:
            return ""
        if cfg.get("qa_puerta_n2") is not True and not _proyecto_m_o_l(raiz):
            return ""
        if m is mp:
            destinos = [d for d in _destinos_push(comando, m.end(), actual) if d and d != "(detached)"]
            destino = next((d for d in destinos if _es_rama_compartida(d, cfg)), "")
        else:
            destino = _base_del_pr(comando, m.end(), repo)
        if not destino:
            return ""
        n2 = _cargar_nivel2()
        en_curso = n2.n2_en_curso(raiz)  # 15/12 (A6): una pasada de nivel 2 viva en segundo plano: no se publica hasta ver su resultado
        if en_curso:
            apuntar({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "evento": "PreToolUse", "decision": "qa_n2_en_curso",
                     "motivo": f"{Path(raiz).name}: {', '.join(str(x) for x in en_curso.get('partes') or [])}"[:150]})
            return (f"QA NIVEL 2 EN CURSO en '{Path(raiz).name}' (desde {n2._hhmm(en_curso)}): espera al aviso de fin de la tarea "
                    f"en segundo plano y comprueba que da OK antes de publicar en '{destino}'.")
        archivos = _archivos_a_publicar(repo, destino)
        sin = n2.partes_sin_sello(raiz, archivos)
        if not sin:
            return ""
        qa_py = AQUI.parent / "antigravity" / "herramientas" / "qa" / "qa.py"
        reales = [x for x, _ in sin if x != "(sin partes)"]
        cmds = " ".join(f'& "{PYTHON_NOVA}" "{qa_py}" nivel2 --proyecto "{raiz}" --parte {x};' for x in reales)
        cmds = f"Pasa {cmds} (una por parte; puedes repartirlas entre subagentes, ver QA_JSON.md)." if reales \
            else "Declara las partes de nivel 2 en el qa.json (ver QA_JSON.md) y pasa el QA nivel 2."
        return (f"QA NIVEL 2 SIN SELLO antes de publicar en '{destino}' de '{Path(raiz).name}': "
                + "; ".join(f"{x} ({mot})" for x, mot in sin) + f". {cmds} Si el usuario quiere publicar igual, que lo apruebe el.")
    except Exception as ex:
        apuntar({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "evento": "PreToolUse", "decision": "qa_n2_error",
                 "motivo": f"puerta_qa_n2: {ex.__class__.__name__}: {str(ex)[:100]}"})
        return ""


# 16/12 (Claude, kit de producción; decisión del usuario: "leer y checklist"): PUERTA DE PRODUCCION. Nova no hace git push a una
# rama de PRODUCCION (main, master, produccion, production, prod, live, release/*; lista "produccion_ramas") de un proyecto
# real ni lanza un despliegue (RE_DESPLIEGUE + RE_DESPLIEGUE_PROD) sin el checklist de produccion de su tipo en OK
# (nova_produccion.sello_valido). Desplegar es produccion siempre: no hace falta que sea proyecto real. Los pushes a
# nova/*, feature/*, develop, staging y todo el trabajo normal pasan. Apagable: "produccion_puerta": false.
RE_DESPLIEGUE_PROD = re.compile(
    r"(?i)" + _ANTES_CMD + r"(?:(?:\.[\\/])?(?:[^\s;|&\"']*[\\/])?"
    r"(?:fastlane(?:\.bat|\.cmd)?\s+(?!(?:env|lanes|actions?|action|list|help|version|--)\b)[\w:]+"
    r"|gradlew(?:\.bat)?\s+[^;|&\n]*?\b(?:publish(?!ToMavenLocal\b)\w*))"
    r"|eas(?:\.cmd)?\s+submit\b"
    r"|eas(?:\.cmd)?\s+build\b[^;|&\n]*--auto-submit\b"
    r"|(?:python[\w.]*\s+-m\s+)?twine\s+upload\b"
    r"|docker\s+push\b"
    r"|kubectl\s+(?:apply|rollout|set\s+image)\b"
    r"|helm\s+(?:upgrade|install)\b"
    r"|ansible-playbook\b"
    # 22/12 (Claude, T-101): se colaban render, ssh que actualiza el servidor, subidas FTP/SFTP y compose remoto
    r"|render(?:\.exe)?\s+deploys?\b(?!\s+list)"
    r"|ssh\b[^;|&\n]*?\s[\w.\-]+@[\w.\-]+\s+[\"']?[^\"'\n]*?(?:\bgit\s+(?:pull|reset|checkout)\b"
    r"|\bdocker(?:-compose|\s+compose)\s+(?:up|pull)\b|\bartisan\s+migrate\b|\bpm2\s+(?:restart|reload)\b|\./deploy[\w.\-]*)"
    r"|docker(?:-compose)?\b[^;|&\n]*?ssh://[^;|&\n]*?\s(?:up|pull|run|deploy)\b"
    r"|curl(?:\.exe)?\b(?=[^;|&\n]*?\s(?-i:-T|--upload-file)\b)(?=[^;|&\n]*?s?ftps?://)"
    r"|winscp(?:\.com|\.exe)?\b[^\n]*?\b(?:put|synchronize\s+remote)\b"
    r"|lftp\b[^\n]*?\bmirror\b[^\n]*?\s(?-i:-R|--reverse)\b"
    r"|(?:rsync|scp)\b[^;|&\n]*?\s[\w.\-]+@[\w.\-]+:"
    r"|gh(?:\s+(?:-R|--repo)\s+\S+)?\s+release\s+create\b)")
RAMAS_PRODUCCION_DEF = ("main", "master", "produccion", "production", "prod", "live")
_PROD_MOD = None


def _cargar_produccion():
    """nova_produccion.py por ruta (esta junto a este archivo). Perezoso: solo se importa si el comando es de produccion."""
    global _PROD_MOD
    if _PROD_MOD is None:
        import importlib.util

        ruta = AQUI / "nova_produccion.py"
        spec = importlib.util.spec_from_file_location("nova_produccion_hook", ruta)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _PROD_MOD = mod
    return _PROD_MOD


def _es_rama_produccion(rama: str, cfg: dict) -> bool:
    lista = cfg.get("produccion_ramas")
    nombres = [str(x) for x in lista] if isinstance(lista, list) else list(RAMAS_PRODUCCION_DEF)
    return rama in nombres or rama.startswith("release/")


def puerta_produccion(comando: str, args: dict) -> str:
    """16/12 (Claude, kit de produccion): mensaje de force_ask si el comando publica en PRODUCCION (git push a una rama de
    produccion de un proyecto real, o un despliegue) y el proyecto no tiene el checklist de produccion en OK (ni, en real
    M/L, el go-live); '' si no aplica. Nunca rompe el hook; un fallo del comprobador pregunta y lo dice."""
    mp = md = None
    try:
        mp = RE_GIT_PUSH_REAL.search(comando)
        md = RE_DESPLIEGUE.search(comando) or RE_DESPLIEGUE_PROD.search(comando)
        if not mp and not md:
            return ""
        cfg = leer_json(CONFIG, {})
        if not isinstance(cfg, dict) or cfg.get("produccion_puerta") is False:
            return ""
        raiz = None
        desconocida = False
        if mp:
            p = _carpeta_antes_de(comando, args, mp.start(), True)
            actual, repo = rama_git(p) if p else ("", None)
            real = proyecto_real_de(str(repo)) if repo else ""
            if real:
                destinos = [d for d in _destinos_push(comando, mp.end(), actual) if d and d != "(detached)"]
                if any(_es_rama_produccion(d, cfg) for d in destinos):
                    raiz = Path(real)
        if raiz is None and md:
            p = _carpeta_antes_de(comando, args, md.start(), False)
            if p is None:
                desconocida = True
            else:
                _, repo = rama_git(p)
                raiz = repo or (p if p.is_dir() else p.parent)
        if raiz is None and not desconocida:
            return ""
        try:
            prod = _cargar_produccion()
        except Exception as ex:
            apuntar({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "evento": "PreToolUse", "decision": "produccion_sin_modulo",
                     "motivo": f"{ex.__class__.__name__}: {str(ex)[:100]}"})
            return _produccion_sin_comprobar(ex)
        guia = AQUI.parent / "antigravity" / "herramientas" / "produccion" / "PRODUCCION.md"
        script = AQUI / "nova_produccion.py"
        if desconocida:
            return (f"PRODUCCION SIN CHECKLIST: no se sabe de que carpeta es este despliegue. Entra con cd a la carpeta del "
                    f"proyecto, lee {guia} y pasa & \"{PYTHON_NOVA}\" \"{script}\" checklist --proyecto \"<carpeta>\" marcando "
                    "cada item OK o 'NO PROBADO: motivo' hasta ver CHECKLIST PRODUCCION: OK. Si el usuario quiere publicar "
                    "igual, que lo apruebe el.")
        horas = cfg.get("produccion_horas", 24)
        horas = float(horas) if isinstance(horas, (int, float)) and not isinstance(horas, bool) and horas > 0 else 24.0
        valido, motivo = prod.sello_valido(raiz, horas)
        if valido:
            return ""
        faltas = prod.faltas_salida(raiz, horas) if hasattr(prod, "faltas_salida") else []
        if any(c == "golive" for c, _ in faltas):  # UN solo mensaje con todo lo que falta, en orden
            pasos = []
            for i, (c, m) in enumerate(faltas, 1):
                if c == "golive":
                    pasos.append(f"{i}) {m}".replace("nova_ciclo_prod.py", f"& \"{PYTHON_NOVA}\" \"{AQUI / 'nova_ciclo_prod.py'}\""))
                else:
                    pasos.append(f"{i}) {m}: pasa & \"{PYTHON_NOVA}\" \"{script}\" checklist --proyecto \"{raiz}\" marcando "
                                 "cada item OK o 'NO PROBADO: motivo' hasta CHECKLIST PRODUCCION: OK")
            titulo = "CHECKLIST NI GO-LIVE" if len(faltas) > 1 else "GO-LIVE"
            return (f"PRODUCCION SIN {titulo} en '{raiz.name}'. Falta todo esto, en este orden: {'; '.join(pasos)}. "
                    f"Guia: {guia}. NO PROBADO no cuenta como OK en el go-live. Si el usuario quiere publicar igual, que lo apruebe el.")
        return (f"PRODUCCION SIN CHECKLIST en '{raiz.name}' ({motivo}): lee {guia} y pasa & \"{PYTHON_NOVA}\" \"{script}\" "
                f"checklist --proyecto \"{raiz}\" marcando cada item OK o 'NO PROBADO: motivo' hasta ver CHECKLIST PRODUCCION: "
                "OK. Si el usuario quiere publicar igual, que lo apruebe el.")
    except Exception as ex:
        apuntar({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "evento": "PreToolUse", "decision": "produccion_error",
                 "motivo": f"puerta_produccion: {ex.__class__.__name__}: {str(ex)[:100]}"})
        return _produccion_sin_comprobar(ex) if mp or md else ""


def _produccion_sin_comprobar(ex: Exception) -> str:
    return (f"PRODUCCION SIN COMPROBAR: el comprobador de produccion ha fallado ({ex.__class__.__name__}: {str(ex)[:80]}). "
            "No se sabe si el checklist y el go-live estan en OK: diselo al usuario; publica solo si lo aprueba el.")


# 02/12 (Claude, a pedido del usuario): FRENO DE PAQUETES INVENTADOS (slopsquatting). Una IA a veces inventa el nombre de un
# paquete y alguien lo registra con malware. Antes de npm/pip install <nombre> se mira el registro oficial.
CACHE_PAQUETES = Path(__file__).resolve().with_name("cache_paquetes.json")
CACHE_PAQUETES_HORAS = 24
PAQUETE_NUEVO_DIAS = 30
NPM_DESCARGAS_MIN = 500
NPM_DESCARGAS_SOBRADAS = 100000  # con tantas descargas semanales no hace falta bajar el paquete entero para ver la edad
RE_INSTALA = re.compile(
    r"(?i)(?:^|[;&|(\n])\s*(?:npx\s+)?(?:&\s*)?(?:\"[^\"]*[\\/]|[^\s\"';|&]*[\\/])?(?:"
    r"(?P<npm>(?:npm|pnpm)(?:\.cmd)?\"?\s+(?:install|i|add)\b|yarn(?:\.cmd)?\"?\s+add\b)"
    r"|(?P<pip>(?:pip3?|python3?(?:\.exe)?\"?\s+-m\s+pip|py\s+(?:-\S+\s+)?-m\s+pip)(?:\.exe)?\"?\s+install\b"
    r"|uv(?:\.exe)?\"?\s+pip\s+install\b|uv(?:\.exe)?\"?\s+add\b))"
    r"(?P<resto>[^;|&\n]*)")
FLAGS_CON_VALOR = {"-r", "--requirement", "-e", "--editable", "-c", "--constraint", "-t", "--target", "--prefix",
                   "--root", "--python", "-C", "--cwd", "--filter", "-w", "--workspace", "--tag", "--platform",
                   "--only-binary", "--no-binary", "--src", "--group", "--python-version"}
FLAGS_REGISTRO_PROPIO = {"-i", "--index-url", "--extra-index-url", "--registry", "-f", "--find-links", "--index",
                         "--default-index"}
RE_NOMBRE_NPM = re.compile(r"(?i)^(@[a-z0-9~-][a-z0-9._~-]*/)?[a-z0-9~-][a-z0-9._~-]*$")
RE_NOMBRE_PIP = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def paquetes_a_instalar(comando: str) -> list[tuple[str, str]]:
    """[(ecosistema, nombre)] de los npm/pnpm/yarn/pip/uv install con nombres. Ignora flags, -r/-e, rutas locales, '.', URLs
    git/http y las instalaciones sin nombres ('npm install' a secas). Quita versiones y respeta @scope/pkg."""
    salida: list[tuple[str, str]] = []
    for m in RE_INSTALA.finditer(comando):
        eco = "npm" if m.group("npm") else "pypi"
        trozos = [t.strip("\"'") for t in re.findall(r"\"[^\"]*\"|'[^']*'|\S+", m.group("resto"))]
        i, nombres, propio = 0, [], False
        while i < len(trozos):
            t = trozos[i]
            i += 1
            if t.startswith("-"):
                flag = t.split("=", 1)[0]
                if flag in FLAGS_REGISTRO_PROPIO:
                    propio = True
                if flag in (FLAGS_CON_VALOR | FLAGS_REGISTRO_PROPIO) and "=" not in t:
                    i += 1
                continue
            nombres.append(t)
        if propio:  # indice/registro propio: el registro oficial no vale para comprobarlo
            continue
        for t in nombres:
            if not t or re.match(r"(?i)^([a-z]:[\\/]|[./\\~]|git\+|file:|github:|gitlab:|http|ssh:|npm:|link:|workspace:)", t) \
                    or "://" in t or re.search(r"(?i)\.(whl|tar\.gz|tgz|zip)$", t):
                continue
            if eco == "npm":
                n = ("@" + t[1:].split("@", 1)[0]) if t.startswith("@") else t.split("@", 1)[0]
                if "/" in n and not n.startswith("@"):
                    continue  # atajo user/repo de GitHub
                if not RE_NOMBRE_NPM.match(n):
                    continue
            else:
                n = re.split(r"[=<>!~;\s\[@]", t, maxsplit=1)[0]
                if not RE_NOMBRE_PIP.match(n):
                    continue
            if (eco, n) not in salida:
                salida.append((eco, n))
    return salida


def _http_json(url: str, tiempo: float = 3.0):
    """GET json con timeout. Devuelve (codigo, datos). Lanza la excepcion si no hay red u otro error (no 404)."""
    import urllib.error
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "nova-hook/1.0", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=tiempo) as r:
            return r.status, json.loads(r.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return 404, None
        raise


def _dias_desde(iso: str) -> float:
    import datetime as _dt
    f = _dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if f.tzinfo is None:
        f = f.replace(tzinfo=_dt.timezone.utc)
    return (_dt.datetime.now(_dt.timezone.utc) - f).total_seconds() / 86400


def comprobar_paquete(eco: str, nombre: str) -> tuple[str, str]:
    """('ok'|'no_existe'|'dudoso'|'sin_red', motivo) consultando el registro oficial (timeout 3 s)."""
    from urllib.parse import quote
    try:
        if eco == "npm":
            codigo, d = _http_json("https://api.npmjs.org/downloads/point/last-week/" + quote(nombre, safe="@/"))
            descargas = int((d or {}).get("downloads") or 0) if codigo == 200 else 0
            if codigo == 200 and descargas >= NPM_DESCARGAS_SOBRADAS:
                return "ok", ""
            codigo, d = _http_json("https://registry.npmjs.org/" + quote(nombre, safe="@"))
            if codigo == 404:
                return "no_existe", ""
            creado = ((d or {}).get("time") or {}).get("created")
            dias = _dias_desde(creado) if creado else 0.0
            if creado and dias < PAQUETE_NUEVO_DIAS:
                return "dudoso", f"se creo hace {int(dias)} dias (menos de {PAQUETE_NUEVO_DIAS})"
            if descargas < NPM_DESCARGAS_MIN:
                return "dudoso", f"solo {descargas} descargas la ultima semana (menos de {NPM_DESCARGAS_MIN})"
            return "ok", ""
        codigo, d = _http_json("https://pypi.org/pypi/" + quote(nombre, safe="") + "/json")
        if codigo == 404:
            return "no_existe", ""
        subidas = [f.get("upload_time_iso_8601") or f.get("upload_time") for fs in ((d or {}).get("releases") or {}).values()
                   for f in fs]
        subidas = [s for s in subidas if s]
        if subidas:
            dias = max(_dias_desde(s) for s in subidas)  # la mas antigua = la primera release
            if dias < PAQUETE_NUEVO_DIAS:
                return "dudoso", f"su primera release es de hace {int(dias)} dias (menos de {PAQUETE_NUEVO_DIAS})"
        return "ok", ""
    except Exception as ex:  # noqa: BLE001 - sin red, timeout, 5xx, json raro
        return "sin_red", type(ex).__name__


def freno_paquetes(comando: str) -> tuple[str, str]:
    """('deny'|'force_ask'|'', mensaje). Solo hace red si el comando instala paquetes CON nombre; resultados OK en cache 24 h."""
    if not re.search(r"(?i)\b(npm|pnpm|yarn|pip3?|uv|pip)\b", comando):
        return "", ""
    lista = paquetes_a_instalar(comando)
    if not lista:
        return "", ""
    cache = leer_json(CACHE_PAQUETES, {})
    if not isinstance(cache, dict):
        cache = {}
    ahora = time.time()
    pendientes = [(e, n) for e, n in lista if ahora - float((cache.get(f"{e}:{n.lower()}") or {}).get("t", 0))
                  > CACHE_PAQUETES_HORAS * 3600]
    resultados: dict[tuple[str, str], tuple[str, str]] = {}
    if pendientes:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(8, len(pendientes))) as pool:
            for par, res in zip(pendientes, pool.map(lambda p: comprobar_paquete(*p), pendientes)):
                resultados[par] = res
        nuevos = False
        for (e, n), (estado, _) in resultados.items():
            if estado == "ok":
                cache[f"{e}:{n.lower()}"] = {"t": ahora}
                nuevos = True
        if nuevos:
            try:
                cache = {k: v for k, v in cache.items() if ahora - float(v.get("t", 0)) < CACHE_PAQUETES_HORAS * 3600}
                tmp = CACHE_PAQUETES.with_suffix(".tmp")
                tmp.write_text(json.dumps(cache, indent=1), encoding="utf-8")
                os.replace(tmp, CACHE_PAQUETES)
            except OSError:
                pass
    registro = {"npm": "npm", "pypi": "PyPI"}
    no_existen = [f"{n}" for (e, n), (s, _) in resultados.items() if s == "no_existe"]
    if no_existen:
        (e, n) = next(par for par, (s, _) in resultados.items() if s == "no_existe")
        return "deny", (f"PAQUETE INEXISTENTE: {', '.join(no_existen)} no está en {registro[e]}. Puede ser un nombre "
                        "inventado por una IA que alguien registre con malware. Comprueba el nombre correcto.")
    dudosos = [f"{n} ({registro[e]}: {m})" for (e, n), (s, m) in resultados.items() if s == "dudoso"]
    sin_red = [n for (e, n), (s, _) in resultados.items() if s == "sin_red"]
    if dudosos or sin_red:
        partes = []
        if dudosos:
            partes.append("PAQUETE SOSPECHOSO: " + "; ".join(dudosos) + ". Puede ser un nombre inventado por una IA "
                          "registrado con malware. El usuario tiene que confirmar que es el paquete correcto.")
        if sin_red:
            partes.append(f"No se pudo comprobar en el registro oficial: {', '.join(sin_red)} (sin red o error del "
                          "registro). El usuario tiene que confirmarlo.")
        return "force_ask", " ".join(partes)
    return "", ""


RE_HERRAMIENTA_SQL = re.compile(r"(?i)sql|query|postgres|supabase|database|mysql|sqlite")
RE_SQL_PELIGRO = re.compile(r"(?is)^\s*(delete\s+from\s+\S+|update\s+\S+\s+set\b.*)$")


def sql_sin_where(texto: str) -> str:
    """Sentencia DELETE FROM / UPDATE ... SET sin WHERE (afecta a toda la tabla). '' si no hay."""
    if not re.search(r"(?i)\b(delete\s+from|update\s+\S+\s+set)\b", texto):
        return ""
    for frase in re.split(r";|\\n|\n|\"|'", texto):
        m = re.search(r"(?is)\b(delete\s+from\s+\S+.*|update\s+\S+\s+set\b.*)", frase)
        if m and not re.search(r"(?i)\bwhere\b", m.group(1)):
            return " ".join(m.group(1).split())
    return ""


RE_GIT_CAMBIA = re.compile(r"(?i)\bgit\b[^;|&]*\b(commit|push|merge|rebase|cherry-pick|am)\b")
RE_GIT_C = re.compile(r'(?i)\bgit\s+-C\s+("([^"]+)"|\'([^\']+)\'|(\S+))')


RE_DOC_EN_SCRATCH = re.compile(
    r"(?i)[\\/]antigravity[\\/]scratch[\\/][^\"'|;&<>\n]*\.(pdf|docx|doc|xlsx|pptx)\b"
)
MAX_LINEAS = 150  # nivel verde: escrituras pequenas dentro de casa se aprueban solas
MAX_LINEAS_NUBE = 400  # 30/11 migracion a Hydrogen: el codigo lo escribe Hydrogen (ya no Qwen); un archivo de mas de
#                        400 lineas de golpe se parte en varios archivos (o el usuario dice 'escribelo tu')
MAX_KB = 200
MAX_LINEAS_RANGO = 800  # 06/12: rango maximo de lineas que se deja leer de un archivo de mas de MAX_KB
EXT_IMAGEN = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
MAX_KB_IMAGEN = 3072  # 26/11: las imagenes hasta 3 MB se pueden ver (no se cuentan como texto)
TOPE_TOKENS = 1_000_000  # 29/11 el usuario: subido de 300k a 1M (con Neon x4 saltaba cada pocos minutos). 09/11: tokens REALES (cache al 10 %); 20/11: ahora coste PONDERADO (nova_cupo.py)
TRAMO_ORQ_PCT = 3  # 20/11: con orquestador, aviso de voz cada 3 % del cupo semanal de Argon/Neon (no frena)


def proyecto_en_estudio(p: Path) -> bool:
    """06/12: la ruta esta dentro de un proyecto que ya usa el estudio de diseno (hay <proyecto>/diseno/estado_estudio.json)."""
    try:
        for d in list(Path(p).parents)[:8]:
            if (d / "diseno" / "estado_estudio.json").is_file():
                return True
    except (OSError, ValueError):
        return False
    return False


# 20/11 (Claude): herramientas del MCP REA que EJECUTAN, depuran, instrumentan o modifican el programa o el movil.
# Sacadas del catalogo real de rea-agents 6.10.1 (263 herramientas). Las de solo lectura pasan libres.
REA_EJECUTA = {
    "capture_native_ui_scenario", "execute_rizin_command", "start_gdb_session", "gdb_console",
    "start_rizin_debug_session", "rizin_debug_command", "start_frida_session", "load_frida_script",
    "resume_frida_session", "instrument_with_frida", "push_adb_file", "install_adb_package", "uninstall_adb_package",
    "start_adb_app", "start_adb_activity", "stop_adb_app", "capture_browser_scenario", "observe_web_execution",
    "capture_electron_scenario", "start_build_computer", "start_build_capture", "capture_process_scenario",
    "record_build_consent",
}


def herramienta_rea_ejecuta(nombre: str) -> str | None:
    n = (nombre or "").lower()
    if "rea" not in n:
        return None
    return next((h for h in REA_EJECUTA if n == h or n.endswith("_" + h) or n.endswith("__" + h)), None)


def consultas_asesor(transcript: str) -> int:
    """20/11: cuantas veces se ha invocado ya al sub-agente asesor en esta conversacion."""
    n = 0
    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for linea in f:
                if '"invoke_subagent"' in linea and "asesor" in linea.lower() and '"tool_calls"' in linea:
                    n += 1
    except OSError:
        pass
    return n


def texto_cupo(des: dict) -> str:
    """', ~2.1 % del cupo semanal de Argon/Neon + 0.8 % de Gemini' (vacio si no hay datos de cupo)."""
    try:
        import nova_cupo

        return f", {nova_cupo.linea_cupo(des)} del cupo semanal" if des.get("pct") else ""
    except Exception:
        return ""
TOPE_CONTEXTO = 100_000  # regla del usuario: contexto de la ventana > 100k -> /compact
MAX_SEGUIDAS = 25
MAX_SEGUIDAS_VOZ = 150  # 17/11: encargos por voz ([voz]): Nova trabaja de corrido; solo frena un bucle sin fin
CARPETAS_BASURA = {
    "node_modules",
    ".git",
    "dist",
    "build",
    ".next",
    "__pycache__",
    ".venv",
    "venv",
    ".turbo",
    ".cache",
}
EXT_PESADAS = {
    ".pdf",
    ".docx",
    ".doc",
    ".xlsx",
    ".xls",
    ".pptx",
    ".ipynb",
    ".jsonl",
    ".parquet",
    ".zip",
    ".mp4",
    ".mov",
    ".db",
    ".sqlite",
    ".log",
}
# 06/12 (auditoria): aqui habia otra EXT_CODIGO (22 extensiones) que la de mas abajo pisaba siempre; quitada.
RE_ESCRIBIR = re.compile(r"write|replace|edit|create_file|save_file", re.IGNORECASE)
RE_LEER = re.compile(
    r"read|view|open_file|cat_file|list_dir|list_files|grep_search|find_by_name", re.IGNORECASE
)
RE_PELIGROSO = re.compile(
    r"(?i)\brm\s+-[a-z]*r[a-z]*f|\brm\s+-[a-z]*f[a-z]*r|Remove-Item\b[^\n]*-Recurse|\brd\s+/s|\brmdir\s+/s|\bdel\s+/[sq]|"
    r"git\s+push\s+[^\n]*(--force|-f\b)|git\s+reset\s+--hard|git\s+clean\s+-[a-z]*f|\bdrop\s+(table|database|schema)\b|"
    r"\btruncate\s+table\b|\bformat\s+[a-z]:|Format-Volume|\bmkfs\b|Clear-Content\b"
)
CLAVES_RUTA = (
    "TargetFile",
    "targetFile",
    "AbsolutePath",
    "absolutePath",
    "path",
    "Path",
    "file_path",
    "filePath",
    "target_file",
    "DirectoryPath",
    "SearchPath",
    "SearchDirectory",
)
CLAVES_TEXTO = (
    "CodeContent",
    "content",
    "Content",
    "code",
    "ReplacementContent",
    "Replacement",
    "new_text",
    "newText",
    "replacement",
    "texto_nuevo",
    "ReplacementChunks",
    "chunks",
)


def leer_json(p: Path, defecto):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return defecto


# 13/12 (Claude, OK del usuario): las pruebas (suites, Doctor) NO ensucian la telemetria real: van a
# telemetria_hooks_pruebas.jsonl (misma carpeta). Se desvia si NOVA_TELEMETRIA_PRUEBAS=1 o si el conv empieza por un
# prefijo de prueba. Solo se desvia el registro por defecto (si una suite apunta REGISTRO a un temporal, se respeta).
RE_CONV_PRUEBA = re.compile(r"(?i)^(prueba|zz-|sonda|t9\d+-|test|doctor)")


def es_telemetria_prueba(fila: dict) -> bool:
    if os.environ.get("NOVA_TELEMETRIA_PRUEBAS") == "1":
        return True
    return bool(RE_CONV_PRUEBA.match(str(fila.get("conv") or "")))


def registro_para(fila: dict) -> Path:
    if REGISTRO.name == "telemetria_hooks.jsonl" and es_telemetria_prueba(fila):
        return REGISTRO.with_name("telemetria_hooks_pruebas.jsonl")
    return REGISTRO


def apuntar(fila: dict) -> None:
    try:
        destino = registro_para(fila)
        destino.parent.mkdir(parents=True, exist_ok=True)
        with destino.open("a", encoding="utf-8") as f:
            f.write(json.dumps(fila, ensure_ascii=False) + "\n")
    except Exception:
        pass


def ruta_de(args: dict) -> str:
    for k in CLAVES_RUTA:
        if isinstance(args.get(k), str):
            return args[k]
    return next(
        (
            v
            for k, v in args.items()
            if isinstance(v, str) and re.search(r"path|file|target|dir", k, re.IGNORECASE)
        ),
        "",
    )


CAR_POR_LINEA = 120  # 02/12 (T-31): una web "apretada" en pocas lineas cuenta por caracteres


def caracteres_nuevos(args: dict) -> int:
    """Caracteres que se van a escribir (mismas claves que lineas_nuevas)."""
    total = 0
    for k in CLAVES_TEXTO:
        v = args.get(k)
        if isinstance(v, str):
            total += len(v)
        elif isinstance(v, list):
            for t in v:
                if isinstance(t, dict):
                    total += sum(len(str(x)) for kk, x in t.items() if re.search(r"replac|new|content", kk, re.IGNORECASE))
    return total


def lineas_nuevas(args: dict) -> int:
    total = 0
    for k in CLAVES_TEXTO:
        v = args.get(k)
        if isinstance(v, str):
            total += v.count("\n") + 1
        elif isinstance(v, list):
            for t in v:
                if isinstance(t, dict):
                    total += sum(
                        str(x).count("\n") + 1
                        for kk, x in t.items()
                        if re.search(r"replac|new|content", kk, re.IGNORECASE)
                    )
    return total


def carpeta_sync_nube(r: str) -> bool:
    """v3.2: la carpeta de Nova Sync en Google Drive SOLO la toca nova_sync.py (blindaje: solo Subir escribe en Drive)."""
    try:
        cfg = json.loads((Path.home() / ".gemini" / "config" / "nova_sync.json").read_text(encoding="utf-8"))
        nube = _w(cfg.get("carpeta", ""))
    except (OSError, ValueError):
        return False
    return bool(nube) and _w(Path(r)).startswith(nube)
# 24/11 (Claude, el usuario: "siempre reemplaza todo el archivo"): VIGILANTE DE REESCRITURAS. Solo MIDE, nunca frena.
# Si Nova sobrescribe entero un archivo que ya existia, compara viejo/nuevo y apunta cuanto cambio de verdad.
# "innecesaria" = archivo de REESCRITURA_MIN_LINEAS+ lineas y menos de REESCRITURA_MAX_PCT % cambiado (debio usar
# edit_file). Lo resume nova_revisor.py (seccion 8). Si un dia se convierte en freno, calibrar con estos datos.
REESCRITURA_MIN_LINEAS = 40
REESCRITURA_MAX_PCT = 30.0
REESCRITURA_COBERTURA_EDIT = 0.7  # una edicion cuenta como "reescribir" si su Target cubre >= 70 % de las lineas
REESCRITURA_MAX_BYTES = 1_500_000  # archivos mas grandes: solo se apunta el tamano (el diff seria lento)
RE_SOBRESCRIBE = re.compile(r"^(write_file|write_to_file|create_file|save_file)$", re.IGNORECASE)
RE_EDITA_TROZO = re.compile(r"^(edit_file|replace_file_content|multi_replace_file_content)$", re.IGNORECASE)
CLAVES_EDIT_VIEJO = ("Target", "TargetContent", "old_string", "old_text", "oldText", "OldString", "target")
CLAVES_EDIT_NUEVO = ("Replacement", "ReplacementContent", "new_string", "new_text", "newText", "NewString", "replacement")
CLAVES_EDIT_LISTA = ("ReplacementChunks", "chunks", "edits")
# 25/11 (el usuario: "activalo"): el vigilante es FRENO en archivos de codigo. 04/12: tambien json, md, yml/yaml y toml.
# No frena si el usuario pide reescribirlo entero en su mensaje. Archivos NUEVOS (no existen en disco) nunca se frenan.
EXT_CODIGO = {".py", ".java", ".kt", ".kts", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".html", ".css", ".scss", ".xml",
              ".cs", ".php", ".dart", ".sql", ".vue", ".gradle", ".ps1", ".sh", ".go", ".rs", ".swift", ".c", ".cpp", ".h"}
# (EXT_CODIGO se usa tambien en el limite de lineas: no tocarlo; tiene_codigo usa EXT_CODIGO_AUDITORIA) vigiladas:
EXT_VIGILADAS = EXT_CODIGO | {".json", ".md", ".yml", ".yaml", ".toml"}
# 29/11 (Claude): "entero"/"completo" sueltos soltaban el freno con frases como "que se vea entero y legible". Ahora
# solo cuenta si habla del ARCHIVO/CODIGO entero.
RE_PIDE_REESCRIBIR = re.compile(
    r"(?i)\b(reescr[ií]b\w*|rehaz\w*|desde\s+cero|sobrescr[ií]b\w*|de\s+nuevo\s+todo|"
    r"(archivo|fichero|c[oó]digo|script|css|html|js)\s+(entero|completo)|"
    r"todo\s+el\s+(archivo|fichero|c[oó]digo|script))\b")
MSG_REESCRITURA = (
    "FRENO DE REESCRITURA (lo vigila un hook): vas a reescribir ENTERO {archivo} ({antes} lineas) para cambiar solo "
    "{cambiadas} ({pct} %). Cambia solo las lineas afectadas con edit_file/replace_file_content (old/new del trozo). "
    "Si de verdad hay que rehacer el archivo, que el usuario lo pida con 'reescribe el archivo entero'.")


def exento_freno_reescritura(conv: str, ruta: str, pedido: str) -> bool:
    """14/12 (Claude): exencion COMUN de FRENO DE REESCRITURA y MODO ARREGLO (antes solo el modo arreglo miraba si el
    archivo lo creo Nova en esta conversacion y el antiguo frenaba archivos recien creados). Exento si el usuario pidio
    reescribir (RE_PIDE_REESCRIBIR) o si Nova creo el archivo en ESTA conversacion (creado_en_conv, mas abajo)."""
    return bool(RE_PIDE_REESCRIBIR.search(pedido or "")) or creado_en_conv(conv, ruta)


def freno_reescritura(conv: str, fila: dict, pedido: str) -> str:
    """Sin 'soltada' (04/12): una reescritura innecesaria se bloquea siempre, salvo exencion comun (ver arriba)."""
    r = fila.get("reescritura") or {}
    ruta = str(fila.get("ruta") or "")
    if not r.get("innecesaria") or Path(ruta).suffix.lower() not in EXT_VIGILADAS \
            or exento_freno_reescritura(conv, ruta, pedido):
        return ""
    fila["reescritura_frenada"] = True
    return MSG_REESCRITURA.format(archivo=Path(ruta).name, antes=r.get("antes"), cambiadas=r.get("cambiadas"),
                                  pct=r.get("pct"))


# 13/12 (Claude, OK del usuario): MODO ARREGLO. Nova reescribia archivos enteros (o editaba medio archivo) para arreglar un
# fallo. En un archivo EXISTENTE de CODIGO (EXT_CODIGO) y >= archivo_pequeno_lineas lineas: escribirlo entero se deniega
# siempre y una edicion que cambie mas de edicion_max_pct % tambien. Excepciones: archivo nuevo o pequeno, OK del usuario
# (RE_PIDE_REESCRIBIR), agente externo (sale antes en main) y archivos creados por Nova en ESTA conversacion
# ("creados:"+conv en ESTADO). Umbral y minimo = LIMITE_CAMBIO / MIN_LINEAS_FRENO de orquestador.py (una sola cifra).
# Config: bloque "modo_arreglo" de nova_hooks_config.json ("activo": false lo apaga).
MODO_ARREGLO_DEFECTO = {"activo": True, "archivo_pequeno_lineas": None, "edicion_max_pct": None}  # None = de orquestador.py


def _cfg_modo_arreglo() -> dict:
    cfg = dict(MODO_ARREGLO_DEFECTO)
    b = leer_json(CONFIG, {}).get("modo_arreglo")
    if isinstance(b, dict):
        cfg.update(b)
    return cfg


def creado_en_conv(conv: str, ruta: str) -> bool:
    return bool(ruta) and ruta.lower() in leer_json(ESTADO, {}).get("creados:" + conv, [])


def apuntar_creado(conv: str, ruta: str) -> None:
    """Apunta (ultimas 200, en minusculas) los archivos que Nova crea en esta conversacion."""
    if not (conv and ruta):
        return
    estado = leer_json(ESTADO, {})
    clave = "creados:" + conv
    if ruta.lower() in estado.get(clave, []):
        return
    estado[clave] = (estado.get(clave, []) + [ruta.lower()])[-200:]
    try:
        ESTADO.write_text(json.dumps(estado), encoding="utf-8")
    except OSError:
        pass


def freno_modo_arreglo(nombre: str, args: dict, conv: str, fila: dict, pedido: str) -> str:
    cfg = _cfg_modo_arreglo()
    r = fila.get("reescritura") or {}
    ruta = str(fila.get("ruta") or "")
    if not cfg.get("activo", True) or not r or r.get("grande") or "antes" not in r or not ruta:
        return ""
    # solo CODIGO: los .md/.json/.yml de informes y estado se reescriben enteros a menudo y es legitimo
    if Path(ruta).suffix.lower() not in EXT_CODIGO or exento_freno_reescritura(conv, ruta, pedido):
        return ""
    limite, minimo, _fn, err = _orquestador()
    if err:
        fila["error_modo_arreglo"] = err
    if cfg.get("edicion_max_pct") is not None:  # override opcional
        limite = float(cfg["edicion_max_pct"]) / 100
    if cfg.get("archivo_pequeno_lineas") is not None:
        minimo = int(cfg["archivo_pequeno_lineas"])
    antes = int(r.get("antes") or 0)
    if antes < minimo:
        return ""
    frac = r.get("frac")
    frac = float(frac) if frac is not None else float(r.get("pct") or 0) / 100
    pct = round(100 * frac, 1)
    nom = Path(ruta).name
    if RE_SOBRESCRIBE.match(nombre or ""):
        fila["modo_arreglo"], fila["modo_arreglo_pct"] = "reescritura", pct
        return (f"MODO ARREGLO: no reescribas {nom} entero ({antes} lineas; esta version cambia {pct} %). Arregla solo "
                "el fallo con edit_file/replace_file_content, solo del trozo afectado. Si de verdad hay que rehacerlo, "
                "que el usuario lo pida con 'reescribe el archivo entero'.")
    if RE_EDITA_TROZO.match(nombre or "") and frac > limite:
        fila["modo_arreglo"], fila["modo_arreglo_pct"] = "edicion_grande", pct
        return (f"MODO ARREGLO: arregla solo el fallo. Esta edicion cambia {round(frac * antes)} de {antes} lineas de "
                f"{nom} ({pct} %, el maximo es {round(limite * 100):g} %). Haz ediciones pequenas, solo del trozo "
                "afectado. Si de verdad hay que rehacerlo, que el usuario lo pida con 'reescribe el archivo entero'.")
    return ""


# 25/11 (Claude, fase 3): REGLAS DE CAPAS (estilo ArchUnit, pocas y claras). En Java MVC: la vista no importa java.sql
# y el controller/dao/repository no importa javax.swing. El mensaje dice como arreglarlo. Una vez por archivo.
REGLAS_CAPAS = (
    (re.compile(r"(?i)[\\/]views?[\\/][^\\/]+\.java$"), re.compile(r"(?m)^\s*import\s+java\.sql\b"),
     "la VISTA no habla con la base de datos: el SQL va en el controller o el DAO, y la vista llama a sus metodos."),
    (re.compile(r"(?i)[\\/](controllers?|dao|repository|repositorio)[\\/][^\\/]+\.java$"),
     re.compile(r"(?m)^\s*import\s+javax\.swing\b"),
     "el CONTROLLER/DAO no toca la interfaz: devuelve datos (List<Object[]>, boolean...) y la vista los pinta y "
     "muestra los mensajes."),
)


def freno_capas(conv: str, ruta: str, args: dict) -> str:
    nuevo = "\n".join(str(args.get(k)) for k in ("Content", "CodeContent", "content", "Replacement", "ReplacementContent")
                      if isinstance(args.get(k), str))
    if not nuevo or not ruta:
        return ""
    for re_ruta, re_import, regla in REGLAS_CAPAS:
        if re_ruta.search(ruta) and re_import.search(nuevo):
            estado = leer_json(ESTADO, {})
            clave = "capas:" + conv
            if ruta.lower() in estado.get(clave, []):
                return ""
            estado[clave] = (estado.get(clave, []) + [ruta.lower()])[-50:]
            try:
                ESTADO.write_text(json.dumps(estado), encoding="utf-8")
            except OSError:
                pass
            return (f"REGLA DE CAPAS (lo vigila un hook): en {Path(ruta).name} {regla} Mueve ese codigo a su capa y "
                    "vuelve a intentarlo (si el proyecto de verdad lo hace asi a proposito, dilo y repite).")
    return ""


def _pares_edicion(args: dict) -> list[tuple[str, str]]:
    """Pares (texto_viejo, texto_nuevo) de una edicion: Target/Replacement, TargetContent/ReplacementContent,
    old_string/new_string... o una lista (ReplacementChunks, Edits...). Sin texto viejo -> '' (= todo el archivo).
    13/12: claves y subclaves insensibles a mayusculas (Edits con OldText/NewText, Target/Replacement...)."""
    def minus(d: dict) -> dict:
        return {str(k).lower(): v for k, v in d.items()}

    def par(d: dict):
        m = minus(d)
        v = next((m[k.lower()] for k in CLAVES_EDIT_VIEJO if isinstance(m.get(k.lower()), str)), "")
        n = next((m[k.lower()] for k in CLAVES_EDIT_NUEVO if isinstance(m.get(k.lower()), str)), None)
        return None if n is None else (v, n)
    m_args = minus(args)
    for k in CLAVES_EDIT_LISTA:
        if isinstance(m_args.get(k.lower()), list):
            pares = [par(t) for t in m_args[k.lower()] if isinstance(t, dict)]
            return [p for p in pares if p]
    p = par(args)
    return [p] if p else []


_ORQ = None


def _orquestador():
    """13/12: (LIMITE_CAMBIO, MIN_LINEAS_FRENO, fraccion_cambiada) de orquestador.py: UNA sola cifra para el freno de
    cambio. Si no se puede importar: respaldo 0.35 / 20 y fraccion_cambiada None (se usa el pct medido aqui)."""
    global _ORQ
    if _ORQ is None:
        try:
            import orquestador as _o

            _ORQ = (float(_o.LIMITE_CAMBIO), int(_o.MIN_LINEAS_FRENO), _o.fraccion_cambiada, "")
        except Exception as ex:  # noqa: BLE001
            _ORQ = (0.35, 20, None, f"{type(ex).__name__}: {ex}"[:150])
    return _ORQ


def medir_reescritura(nombre: str, args: dict) -> dict | None:
    escribe = bool(RE_SOBRESCRIBE.match(nombre or ""))
    edita = bool(RE_EDITA_TROZO.match(nombre or ""))
    if not (escribe or edita) or args.get("Append") is True:
        return None
    ruta = ruta_de(args)
    if not ruta:
        return None
    nuevo, cobertura = None, 1.0
    if escribe:
        nuevo = next((args[k] for k in ("Content", "CodeContent", "content", "code") if isinstance(args.get(k), str)), None)
        if nuevo is None:
            return None
    else:
        pares = _pares_edicion(args)
        if not pares:
            return None
    p = Path(ruta)
    try:
        if not p.is_file():
            return None  # archivo nuevo: escribirlo entero es lo normal
        tam = p.stat().st_size
        if tam > REESCRITURA_MAX_BYTES:
            return {"antes_bytes": tam, "grande": True}
        viejo = p.read_bytes().decode("utf-8", errors="replace").lstrip("﻿")
    except OSError:
        return None
    import difflib

    a = viejo.splitlines()
    if edita:
        # resultado de aplicar las ediciones (en orden) y que parte del archivo cubren los textos a sustituir
        texto, cubiertas = viejo.replace("\r\n", "\n"), 0
        for v, n in pares:
            v, n = v.replace("\r\n", "\n"), n.replace("\r\n", "\n")
            if not v:  # sin texto viejo: sustituye todo el archivo
                texto, cubiertas = n, len(a)
            elif v in texto:
                cubiertas += v.count("\n") + 1
                texto = texto.replace(v, n, 1)
            else:
                return None  # el Target no esta: la edicion va a fallar sola, no hay nada que medir
        nuevo = texto
        cobertura = min(1.0, cubiertas / max(len(a), 1))
    b = nuevo.lstrip("﻿").splitlines()
    cambiadas = 0
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != "equal":
            cambiadas += max(i2 - i1, j2 - j1)
    pct = round(100.0 * cambiadas / max(len(a), len(b), 1), 1)
    frac, err_orq = None, ""
    try:  # 13/12: la cifra del MODO ARREGLO es la de orquestador.py (fraccion_cambiada, una sola formula)
        fn = _orquestador()[2]
        frac = round(fn(viejo.replace("\r\n", "\n"), nuevo.lstrip("\ufeff")), 3) if fn else None
    except Exception as ex:  # noqa: BLE001
        err_orq = f"{type(ex).__name__}: {ex}"[:100]
    return {
        "frac": frac,
        "err_orq": err_orq,
        "antes": len(a),
        "despues": len(b),
        "cambiadas": cambiadas,
        "pct": pct,
        "cobertura": round(cobertura, 2),
        "innecesaria": len(a) >= REESCRITURA_MIN_LINEAS and pct < REESCRITURA_MAX_PCT
        and cobertura >= (REESCRITURA_COBERTURA_EDIT if edita else 0.0),
    }


# 04/12 (Claude, el usuario): RAMAS. Nova trabaja en ramas nova/<encargo> con commits locales por paso; main/master/develop
# o HEAD separado no se editan. Solo lee .git\HEAD (sin lanzar git). No aplica a ~/.gemini (su propia casa).
RAMAS_NO_EDITAR = {"main", "master", "develop"}
EDITS_SIN_COMMIT_AVISO = 8
RE_PIDE_EN_MAIN = re.compile(r"(?i)\b(en|sobre)\s+(la\s+rama\s+)?(main|master|develop)\b|sin\s+(crear\s+)?(una\s+)?rama")
# permiso del usuario para lo que sale de lo local o toca la historia (su mensaje, no el de Nova)
RE_PIDE_GIT_REMOTO = re.compile(
    r"(?i)\b(push|haz\s+(el\s+)?(push|merge)|merge|fusion\w*|rebase|reset|force|forz\w*|"
    r"sube\s+(los\s+cambios|el\s+c[oó]digo|(a|al)\s+(git|github|el\s+repo|remoto|main))|s[uú]be(lo|la|los)\s+a\s+(git|github)|"
    r"borra\s+la\s+rama|elimina\s+la\s+rama|publica\w*)\b")
RE_PIDE_COMMIT = re.compile(r"(?i)\b(commit\w*|conf[ií]rma\w*\s+los\s+cambios|guarda\s+en\s+git)\b")
RE_GIT_PELIGROSO = re.compile(
    r"(?i)(?:^|[;&|(\n])\s*git(?:\s+-C\s+(?:\"[^\"]*\"|'[^']*'|\S+)|\s+-c\s+\S+)*\s+"
    r"(push|merge|rebase|cherry-pick|am|reset\s+[^;|&\n]*--hard|clean\s+[^;|&\n]*-[a-z]*f|"
    r"branch\s+[^;|&\n]*(-D\b|-d\b|--delete\b|-M\b|-m\b)|update-ref\s+-d|[^;|&\n]*--force\b|[^;|&\n]*--force-with-lease\b)")
RE_GIT_COMMIT = re.compile(
    r"(?i)(?:^|[;&|(\n])\s*git(?:\s+-C\s+(?:\"[^\"]*\"|'[^']*'|\S+)|\s+-c\s+\S+)*\s+commit\b")


def rama_actual(p: Path) -> tuple[str, Path | None]:
    """(rama COMPLETA, raiz del repo): 'nova/x', 'main', '(detached)'. ('', None) si no hay repo. Solo lee .git\\HEAD."""
    try:
        d = p
        while not d.exists() and d != d.parent:  # el archivo (o su carpeta) puede no existir aun
            d = d.parent
        d = d if d.is_dir() else d.parent
        for carpeta in [d, *d.parents]:
            g = carpeta / ".git"
            if g.is_file():
                destino = Path(g.read_text(encoding="utf-8").split(":", 1)[1].strip())
                g = destino if destino.is_absolute() else (carpeta / destino)
            if (g / "HEAD").is_file():
                head = (g / "HEAD").read_text(encoding="utf-8").strip()
                return (head[len("ref: refs/heads/"):] if head.startswith("ref: refs/heads/") else
                        head.split("/", 3)[-1] if head.startswith("ref:") else "(detached)"), carpeta
            if carpeta == carpeta.parent:
                break
    except (OSError, IndexError, ValueError):
        pass
    return "", None


def _en_gemini(p: Path) -> bool:
    try:
        p.resolve().relative_to((Path.home() / ".gemini").resolve())
        return True
    except (ValueError, OSError):
        return False


def freno_rama_edicion(nombre: str, args: dict, pedido: str) -> str:
    """Editar/escribir un archivo de un repo git que esta en main/master/develop o HEAD separado -> mensaje de deny."""
    if not RE_ESCRIBIR.search(nombre):
        return ""
    ruta = ruta_de(args)
    if not ruta or RE_PIDE_EN_MAIN.search(pedido):
        return ""
    try:
        p = Path(ruta)
        if not p.is_absolute() or _en_gemini(p) or any(t in (".git", ".venv", "node_modules", "__pycache__")
                                                         for t in p.parts):
            return ""
        rama, repo = rama_actual(p)
    except (OSError, ValueError):
        return ""
    if not repo or _en_gemini(repo):
        return ""
    if rama.lower() in RAMAS_NO_EDITAR or rama == "(detached)":
        return (f"RAMA {rama.upper()}: estas en '{rama}' ({repo.name}). Crea antes una rama: git checkout -b "
                "nova/<encargo-corto> (no trabajes en main). Luego edita y haz commit local de cada paso.")
    return ""


def _carpeta_git(comando: str, args: dict) -> Path | None:
    m = RE_GIT_COMMIT.search(comando) or RE_GIT_PELIGROSO.search(comando)
    return _carpeta_antes_de(comando, args, m.start() if m else 0, True)


def regla_git_ramas(comando: str, args: dict, pedido: str, conv: str, real: bool = False) -> tuple[str, str]:
    """04/12 (Claude, el usuario): git add/commit LOCAL sin pedir permiso solo en ramas nova/*. Push, merge, rebase,
    reset --hard, --force y borrar ramas -> pregunta al usuario (salvo que su mensaje lo pida). Commit en main u otra
    rama que no es nova/* -> pregunta. Repos de ~/.gemini y carpetas sin git: sin cambios. (decision, motivo)."""
    if not comando or not re.search(r"(?i)\bgit\b", comando):
        return "", ""
    pelig = RE_GIT_PELIGROSO.search(comando) or RE_GIT_PUSH_REAL.search(comando)
    commit = RE_GIT_COMMIT.search(comando)
    if not pelig and not commit:
        return "", ""
    p = _carpeta_git(comando, args)
    if not p:
        return "", ""
    rama, repo = rama_actual(p)
    if not repo or _en_gemini(repo):
        return "", ""
    if pelig:
        if RE_PIDE_GIT_REMOTO.search(pedido):
            return "", ""
        return "force_ask", (
            f"GIT NECESITA OK DEL USUARIO: '{pelig.group(0).strip(' ;&|(')[:60]}' (rama '{rama}') sale de lo local o toca la "
            "historia. Nova solo hace git add/commit locales en ramas nova/*; push, merge, rebase, reset --hard, "
            "--force y borrar ramas los autoriza el usuario.")
    if rama.startswith("nova/") or RE_PIDE_COMMIT.search(pedido):
        return "", ""
    if rama.lower() not in ("main", "master", "(detached)") and (real or proyecto_real_de(str(repo))):
        return "", ""  # 10/12: proyecto real: commit local en cualquier rama que no sea main/master
    return "force_ask", (
        f"COMMIT FUERA DE RAMA nova/: estas en '{rama}'. Crea antes una rama: git checkout -b nova/<encargo-corto> "
        "(no trabajes en main) y haz ahi el commit local. En otra rama, solo con OK del usuario.")


def contar_ediciones(conv: str, nombre: str, args: dict, comando: str) -> str:
    """Aviso suave: en una rama nova/* con mas de EDITS_SIN_COMMIT_AVISO ediciones sin commit. Estado por conversacion."""
    if not conv:
        return ""
    try:
        estado = leer_json(ESTADO, {})
        clave = "ediciones:" + conv
        e = estado.get(clave, {"n": 0})
        ruta = ruta_de(args)
        cambio = False
        if comando and RE_GIT_COMMIT.search(comando):
            e, cambio = {"n": 0}, True
        elif ruta and RE_ESCRIBIR.search(nombre) and Path(ruta).is_absolute():
            rama, repo = rama_actual(Path(ruta))
            if repo and rama.startswith("nova/") and not _en_gemini(repo):
                e["n"] = int(e.get("n", 0)) + 1
                cambio = True
        if cambio:
            estado[clave] = e
            ESTADO.write_text(json.dumps(estado), encoding="utf-8")
        if e.get("n", 0) > EDITS_SIN_COMMIT_AVISO:
            return (f"AVISO (no bloquea): llevas {e['n']} ediciones en esta rama sin commit. Haz commit del paso "
                    "terminado (git add <archivos> && git commit -m '...').")
    except (OSError, ValueError, TypeError):
        pass
    return ""


def protegida(ruta: str) -> bool:
    if not ruta:
        return False
    p = Path(ruta)
    if carpeta_sync_nube(ruta):
        return True
    if "nova_voz_clon" in _w(p) or "voz_clon" in [x.lower() for x in p.parts]:
        return True  # v3.2: pack de voz (voces con licencia propia y su aceptacion): Nova no lo toca a mano
    if _w(p).startswith(_GEM) and any(parte.lower() in PROTEGIDAS for parte in p.parts):
        return True
    if _w(p).startswith(PROTEGIDAS_RUTAS):
        return True
    return any((c / MARCA_PROTEGIDO).exists() for c in p.parents)


PRECIO_CACHE = 0.10  # 09/11: Gemini cobra la entrada leida de cache con un 90 % de descuento (cache implicita)


def gasto(transcript: str) -> tuple[int, int, int, dict]:
    """(coste PONDERADO de la conversacion, herramientas seguidas desde el ultimo mensaje del usuario, tamano del
    contexto en la ultima llamada, desglose {nuevos, cache, salida, bruto, real, ponderado, pct, orquestador...}).
    20/11 (Claude, el usuario: "el orquestador se come el cupo semanal de un tiron"): se mide con nova_cupo.py, que pondera
    por modelo (Flash/Hydrogen x1, Neon/Argon x4, Opus x10) y calcula el % del cupo semanal. Antes todos contaban igual."""
    try:
        import nova_cupo

        r = nova_cupo.medir(transcript)
        return r["ponderado"], r["seguidas"], r["contexto"], r
    except Exception:  # si nova_cupo falla, el calculo de siempre (sin ponderar)
        pass
    nuevos = cache = salida = 0
    seguidas, contexto = 0, 0
    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for linea in f:
                try:
                    o = json.loads(linea)
                except ValueError:
                    continue
                if o.get("type") == "PLANNER_RESPONSE":
                    nuevos += int(o.get("input_tokens") or 0)
                    cache += int(o.get("cache_read_tokens") or 0)
                    salida += int(o.get("output_tokens") or 0)
                    contexto = int(o.get("input_tokens") or 0) + int(
                        o.get("cache_read_tokens") or 0
                    )
                if o.get("type") == "USER_INPUT":
                    seguidas = 0
                seguidas += len(o.get("tool_calls") or [])
    except OSError:
        pass
    real = int(nuevos + cache * PRECIO_CACHE + salida)
    return (
        real,
        seguidas,
        contexto,
        {
            "nuevos": nuevos,
            "cache": cache,
            "salida": salida,
            "bruto": nuevos + cache + salida,
        },
    )


# Orden de Nova (08/11): dentro de .gemini\antigravity, los ARCHIVOS NUEVOS solo se crean en estas carpetas.
ANTIGRAVITY = (Path.home() / ".gemini" / "antigravity").resolve()
CARPETAS_PERMITIDAS = {
    "scratch": "herramientas o scripts nuevos (pasan por inspeccion del usuario y Claude)",
    "documentos_generados": "todo documento, imagen o txt que genere Nova (por proyecto: documentos_generados\\<proyecto>\\)",
    "proyectos": "ideas (_ideas\\<nombre>.md) y conocimiento de cada proyecto (README.md, docs\\)",
    "temporal": "adjuntos del chat (lo gestiona el puente)",
    "brain": "artefactos propios de Antigravity",
    "conversations": "Antigravity",
    "cache": "Antigravity",
    "log": "Antigravity",
    "daemon": "Antigravity",
}


def sitio_no_permitido(p: Path) -> str:
    """'' si se puede escribir. Editar un archivo que YA existe siempre se permite (tasks.md, mis_quejas.md...)."""
    try:
        r = p.resolve()
        rel = r.relative_to(ANTIGRAVITY)
    except (ValueError, OSError):
        return ""  # fuera de antigravity (proyectos del Escritorio, etc.): no aplica
    if r.exists() or not rel.parts:
        return ""
    if rel.parts[0] in CARPETAS_PERMITIDAS:
        return ""
    if tuple(x.lower() for x in rel.parts[:2]) == ("automatizaciones", "propuestas"):
        return ""  # 15/12 (Claude, A0): las propuestas de automatizaciones (las activa el usuario)
    guia = "; ".join(f"{k}\\ = {v}" for k, v in list(CARPETAS_PERMITIDAS.items())[:4])
    return (
        f"No se crean archivos nuevos en antigravity\\{rel.parts[0]}\\. Cada cosa en su sitio: {guia}. "
        f"Vuelve a crearlo en la carpeta que toca."
    )


EXT_WEB = {
    ".html",
    ".htm",
    ".css",
    ".scss",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".vue",
    ".svelte",
    ".astro",
}
AUTORIZA_CODIGO = (
    AQUI / ".autoriza_codigo.json"
)  # lo escribe nova_hook_turno.py con cada mensaje del usuario
NOVA_TAREA = str(Path.home() / ".gemini" / "antigravity" / "scripts" / "nova_tarea.py")
ESTUDIO = str(Path.home() / ".gemini" / "antigravity" / "herramientas" / "estudio_web" / "estudio.py")  # 15/11: webs
# 06/12 (auditoria, OK el usuario): la puerta de TODA web es el estudio de diseno (web.py diseno); estudio.py ficha solo dentro.
WEB_DISENO = str(Path.home() / ".gemini" / "antigravity" / "herramientas" / "diseno" / "web.py")


def autoriza_web(conv: str) -> bool:
    return bool(conv) and leer_json(AUTORIZA_CODIGO, {}).get(conv) is True


# 14/12 (Claude, QA ligero): CANDADO DEL QA (logica pura en nova_qa_candado.py; aqui solo el cableado).
#  1) sellos .qa_sello*.json: nunca se escriben ni borran a mano (ni con permiso: solo los escribe qa.py al pasar);
#  2) qa.json de un proyecto REAL: no se debilita sin el OK del usuario (endurecerlo si); proyecto no real: libre;
#  3) auditorias y QA n2/n3: solo al cerrar. En construccion, una por tipo y mensaje del usuario.
# Un fallo del candado (salvo los sellos, que es un regex) no bloquea: se apunta en la telemetria y sigue.
_QACAN = None
RE_RUIDO_REDIR = re.compile(r"(?i)\d?>&\d|\d?>\s*\$null|\d?>\s*nul\b")
RE_CMD_ESCRIBE_CODIGO = re.compile(
    r"(?i)\bopen\s*\(|\.write\w*\(|json\.dump|write_text|write_bytes|WriteAllText|sed\s+-i|Clear-Content")
AUDIT_MAX_CLAVES = 30
MSG_SELLO = ("SELLO DEL QA: {n} no se escribe ni se borra a mano (ni con permiso): el sello solo lo escribe qa.py al "
             "pasar. Pasa el QA de verdad (qa.py nivel1).")


def _qacan():
    global _QACAN
    if _QACAN is None:
        if str(AQUI) not in sys.path:
            sys.path.insert(0, str(AQUI))
        import nova_qa_candado

        _QACAN = nova_qa_candado
    return _QACAN


def _dir_proyectos_qa() -> Path:
    """Misma carpeta que proyectos_dir() de qa.py (NOVA_QA_PROYECTOS > nova_rutas > ~/.gemini/antigravity/proyectos)."""
    env = os.environ.get("NOVA_QA_PROYECTOS")
    if env:
        return Path(env)
    try:
        return _nova_rutas_reg.proyectos_dir(crear=False)
    except Exception:
        return Path.home() / ".gemini" / "antigravity" / "proyectos"


def _nombres_reales() -> set:
    out: set = set()
    try:
        if str(AQUI) not in sys.path:
            sys.path.insert(0, str(AQUI))
        import nova_reales

        d = nova_reales._datos_cacheados()
        for x in d.get("repos", []):
            out.add(str(x.get("nombre") or "").lower())
        for x in d.get("rutas", []):
            if isinstance(x, dict):
                out.add(str(x.get("nombre") or "").lower())
                out.add(Path(str(x.get("ruta") or "x")).name.lower())
            else:
                out.add(Path(str(x)).name.lower())
    except Exception:
        pass
    cfg = leer_json(CONFIG, {})
    for x in (cfg.get("proyectos_reales") or []) if isinstance(cfg, dict) else []:
        out.add(Path(str(x)).name.lower())
    out.discard("")
    return out


def qa_json_real(ruta: str) -> str:
    """Nombre del proyecto REAL al que pertenece este qa.json (<raiz>/qa.json o <proyectos_dir>/<nombre>/qa.json), o ''."""
    raiz = proyecto_real_de(ruta)
    if raiz:
        return Path(raiz).name
    p = Path(ruta)
    if p.is_absolute() and _norm(str(p.parent.parent)) == _norm(str(_dir_proyectos_qa())) \
            and p.parent.name.lower() in _nombres_reales():
        return p.parent.name
    return ""


def qa_json_debilitado(nombre: str, args: dict, ruta: str) -> list:
    """Motivos por los que esta escritura/edicion/borrado del qa.json lo debilita ([] = no, o no existia)."""
    m = _qacan()
    p = Path(ruta)
    try:
        if not p.is_file():
            return []  # no habia qa.json: crearlo es libre
        viejo_txt = p.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    except OSError:
        return []
    viejo = m.parsear(viejo_txt)
    if not isinstance(viejo, dict):
        return []  # el actual ya esta roto: no hay nada que debilitar
    if RE_HERRAMIENTA_BORRA.search(nombre):
        return m.debilita(viejo, None)
    contenido = next((args[k] for k in ("Content", "CodeContent", "content", "code") if isinstance(args.get(k), str)), None)
    if contenido is not None:
        nuevo_txt = viejo_txt + contenido if args.get("Append") is True else contenido
    else:
        pares = _pares_edicion(args)
        trozos = [args] + [t for k in CLAVES_EDIT_LISTA if isinstance(args.get(k), list)
                           for t in args[k] if isinstance(t, dict)]
        con_lineas = any(str(k).lower() in ("startline", "endline") for t in trozos for k in t)
        nuevo_txt = m.aplicar_edicion(viejo_txt, pares, con_lineas)
        if nuevo_txt is None:
            return ["no se puede comprobar la edicion"]
    return m.debilita(viejo, m.parsear(nuevo_txt))


def _estado_auditorias(conv: str, pedido: str) -> tuple:
    import hashlib

    h = hashlib.sha1(pedido.encode("utf-8", errors="replace")).hexdigest()[:12]
    estado = leer_json(ESTADO, {})
    e = estado.get("auditn23:" + conv)
    if not isinstance(e, dict) or e.get("h") != h:
        e = {"h": h, "tipos": [], "t": time.time()}
    return estado, e


def auditoria_ya_pasada(conv: str, pedido: str, tipos: list) -> str:
    """Primer tipo de 'tipos' que ya se paso con ESTE mensaje del usuario en esta conversacion, o ''."""
    _, e = _estado_auditorias(conv, pedido)
    return next((t for t in tipos if t in e.get("tipos", [])), "")


def marcar_auditoria(conv: str, pedido: str, tipos: list) -> None:
    """Apunta en ESTADO (clave auditn23:<conv>, con el sha1 del mensaje del usuario) los tipos pasados; recorta a 30 claves."""
    if not (conv and tipos):
        return
    estado, e = _estado_auditorias(conv, pedido)
    e["tipos"] = sorted(set(e.get("tipos", [])) | set(tipos))
    e["t"] = time.time()
    estado["auditn23:" + conv] = e
    claves = sorted((k for k in estado if k.startswith("auditn23:")), key=lambda k: float((estado[k] or {}).get("t") or 0))
    for k in claves[:-AUDIT_MAX_CLAVES]:
        estado.pop(k, None)
    ESTADO.write_text(json.dumps(estado), encoding="utf-8")


def regla_qa_candado(nombre: str, args: dict, comando: str, ruta: str, conv: str, perm: bool, pedido: str) -> tuple[str, str]:
    """('deny', mensaje) o ('', '') si el candado del QA no dice nada. Ver el comentario de arriba."""
    escribe_tool = bool(RE_ESCRIBIR.search(nombre) or RE_HERRAMIENTA_BORRA.search(nombre))
    mueve_tool = bool(re.search(r"(?i)move|rename|copy", nombre))
    limpio = RE_RUIDO_REDIR.sub(" ", comando) if comando else ""
    escribe_cmd = bool(limpio and (RE_CMD_ESCRIBE.search(limpio) or RE_CMD_NUNCA_SOLO.search(limpio)))
    # 2) sellos: SIEMPRE deny (ni con permiso)
    if escribe_tool or mueve_tool:
        rutas = [ruta] + [v for k, v in args.items()
                          if isinstance(v, str) and len(v) < 400 and re.search(r"(?i)path|file|target|dest|src|source|dir|name", k)]
        sello = next((r for r in rutas if r and es_sello_qa(r)), "")
        if sello:
            return "deny", MSG_SELLO.format(n=Path(sello).name)
    if limpio and re.search(r"(?i)\.qa_sello", limpio) and (escribe_cmd or RE_CMD_ESCRIBE_CODIGO.search(limpio)):
        return "deny", MSG_SELLO.format(n=".qa_sello*.json")
    try:
        # 3) qa.json de un proyecto REAL: no se debilita sin el OK del usuario
        if escribe_tool and ruta and _qacan().es_qa_json(ruta):
            proy = qa_json_real(ruta)
            if proy:
                motivos = qa_json_debilitado(nombre, args, ruta)
                if motivos and not perm:
                    return "deny", (f"CANDADO QA: ese cambio debilita el qa.json de {proy} ({'; '.join(motivos)[:300]}). "
                                    "Endurecerlo si puedes; debilitarlo solo con el OK del usuario." + MSG_PIDE_PERMISO)
        if escribe_cmd and re.search(r"(?i)qa\.json", limpio):
            cands = [next(g for g in m.groups() if g) for m in RE_RUTA_EN_CMD.finditer(limpio)]
            cands = [c for c in cands if _qacan().es_qa_json(c)]
            cwd = str(args.get("Cwd") or args.get("cwd") or "")
            if cwd and re.search(r"(?i)(?<![\w.\\/:-])qa\.json\b", limpio):
                cands.append(str(Path(cwd) / "qa.json"))
            for c in cands:
                proy = qa_json_real(c)
                if proy and not perm:
                    return "deny", (f"CANDADO QA: ese comando escribe el qa.json de {proy} y no se puede comprobar si lo "
                                    "debilita. Cambialo con edit_file/replace_file_content (endurecerlo si puedes; "
                                    "debilitarlo solo con el OK del usuario)." + MSG_PIDE_PERMISO)
        # 4) auditorias y QA n2/n3: al cerrar, no en construccion
        tipos = _qacan().tipos_auditoria(comando)
        if tipos and conv and not perm and not _qacan().pide_cierre(pedido):
            ya = auditoria_ya_pasada(conv, pedido, tipos)
            if ya:
                return "deny", (f"AUDITORIA/QA N2-N3 AL CERRAR: ya pasaste {ya} en este encargo. Mientras construyes solo "
                                "qa.py nivel1 (una pasada al cerrar). Si hace falta otra, que te la pida el usuario.")
    except Exception as ex:
        apuntar({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "evento": "PreToolUse", "decision": "qa_candado_error",
                 "motivo": f"regla_qa_candado: {ex.__class__.__name__}: {str(ex)[:100]}"})
    return "", ""


def ejecuta_script_qa(comando: str, pos: int, ruta: str) -> bool:
    """True si 'ruta' (un .py dentro de herramientas\\qa) va justo detras de un interprete: se EJECUTA, no se escribe."""
    r = _norm(ruta)
    if not (r.startswith(_QA_DIR + "\\") and r.endswith(".py")):
        return False
    prev = re.split(r";|&&|\n|\|", comando[:pos])[-1]
    return bool(re.search(r"(?i)(python[\w.]*|\bpy(?:\.exe)?|uv\s+run|nova_python)[\"']?\s+(?:-[\w-]+\s+)*[\"']?$", prev))


def es_sello_qa(ruta: str) -> bool:
    """.qa_sello*.json (regex puro; si el modulo no cargase, el mismo criterio a mano)."""
    nombre = re.split(r"[\\/]", str(ruta or "").strip().strip("\"'"))[-1]
    return bool(re.match(r"(?i)^\.qa_sello[\w.\-]*$", nombre))


# 15/12 (Claude, A0 del plan de automatizaciones): CANDADO DE AUTOMATIZACIONES. Una automatizacion de Antigravity es un
# sidecar.json ("builtin": "schedule") en config\sidecars\<id>\ (o el sidecars.json de un plugin) que abre conversaciones
# de Nova solas, por cron. Nova las PROPONE en antigravity\automatizaciones\propuestas\ (libre) y las activa el usuario: crear,
# editar, renombrar o borrar un sidecar.json / sidecars.json / user_config.json de sidecar (o lo que sea dentro de
# config\sidecars\), por herramienta o por comando, solo con su permiso (el mismo que la zona blindada: permiso_usuario).
# Tambien la herramienta schedule con CronExpression (programacion recurrente); los temporizadores de un solo uso
# (DurationSeconds) siguen libres. Solo regex y cadenas, sin disco: rapido y sin excepciones (desde agy 1.5.25 un
# PreToolUse que falla deja pasar; y config\ sigue ademas en la ZONA BLINDADA como red de seguridad).
_SIDECARS_DIR = _CFG + "\\sidecars"
_PROPUESTAS = _w(Path.home() / ".gemini" / "antigravity" / "automatizaciones" / "propuestas")
RE_CMD_AUTOM = re.compile(r"(?i)config[\\/]+sidecars\b|\bsidecars?\.json\b|sidecar_data[\\/][^;|&\n]*user_config\.json"
                          r"|\bagentapi(?:\.bat)?\b[^;|&\n]*\bsidecar")
RE_PROPUESTA_EN_CMD = re.compile(r"(?i)automatizaciones[\\/]+propuestas[\\/][^\s\"'`;|&<>]*")
RE_CLAVE_RUTA_AUTOM = re.compile(r"(?i)path|file|target|dest|src|source|dir|name")
MSG_AUTOM = ("AUTOMATIZACION: crear, cambiar, borrar o activar automatizaciones (config\\sidecars, sidecar.json, "
             "sidecars.json o schedule con cron) no lo haces tu sin el OK del usuario.\n"
             "Escribe la propuesta en antigravity\\automatizaciones\\propuestas\\<id>\\sidecar.json y dile al usuario que "
             "la revise y la active el.")


def es_archivo_automatizacion(ruta: str) -> bool:
    """True si escribir/borrar esta ruta crea, cambia o activa una automatizacion (propuestas\\ no cuenta)."""
    r = str(ruta or "").strip().strip("\"'").replace("/", "\\")
    if not r:
        return False
    if r.startswith("~\\") or r == "~":
        r = str(Path.home()) + r[1:]
    r = ntpath.normpath(_w(r)).rstrip("\\")
    if r == _PROPUESTAS or r.startswith(_PROPUESTAS + "\\"):
        return False
    if r == _SIDECARS_DIR or r.startswith(_SIDECARS_DIR + "\\"):
        return True
    nombre = r.rsplit("\\", 1)[-1]
    if nombre == "user_config.json":
        return "sidecar" in r
    return nombre in ("sidecar.json", "sidecars.json")


def regla_automatizaciones(nombre: str, args: dict, comando: str, ruta: str, perm: bool) -> tuple[str, str]:
    """('deny', MSG_AUTOM) o ('', ''). Con permiso del usuario no dice nada (la zona blindada lo deja pasar por permiso)."""
    try:
        if perm:
            return "", ""
        if nombre == "schedule" and str(args.get("CronExpression") or "").strip():
            return "deny", MSG_AUTOM
        if RE_ESCRIBIR.search(nombre) or RE_HERRAMIENTA_BORRA.search(nombre) or re.search(r"(?i)move|rename|copy", nombre):
            rutas = [ruta] + [v for k, v in args.items()
                              if isinstance(v, str) and len(v) < 400 and RE_CLAVE_RUTA_AUTOM.search(k)]
            if any(es_archivo_automatizacion(r) for r in rutas if r):
                return "deny", MSG_AUTOM
        if comando:
            limpio = RE_PROPUESTA_EN_CMD.sub(" ", RE_RUIDO_REDIR.sub(" ", comando))
            if RE_CMD_AUTOM.search(limpio) and (RE_CMD_ESCRIBE.search(limpio) or RE_CMD_NUNCA_SOLO.search(limpio)
                                                 or RE_CMD_ESCRIBE_CODIGO.search(limpio)
                                                 or re.search(r"(?i)\bagentapi\b", limpio)):
                return "deny", MSG_AUTOM
    except Exception as ex:
        apuntar({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "evento": "PreToolUse", "decision": "autom_candado_error",
                 "motivo": f"regla_automatizaciones: {ex.__class__.__name__}: {str(ex)[:100]}"})
    return "", ""


# 15/12 (Claude, F1 del plan de las 7 capas): PUERTA DE LAS CAPAS 01-02 (logica en nova_capas.py; aqui el cableado).
#  1) sello .prd_aprobado.json: nunca a mano (ni con permiso): lo escribe el hook de turno con "apruebo el PRD";
#  2) clave "tamano" del qa.json de un proyecto REAL: la fija el usuario ("tamano M"), Nova no la cambia sin su permiso;
#  3) proyecto REAL con tamano M o L: nada de codigo de la aplicacion sin PRD aprobado y ARQUITECTURA.md (docs libres).
# Un fallo aqui (salvo el sello) no bloquea: se apunta en la telemetria y sigue.
_CAPAS = None


def _capas():
    global _CAPAS
    if _CAPAS is None:
        if str(AQUI) not in sys.path:
            sys.path.insert(0, str(AQUI))
        import nova_capas

        _CAPAS = nova_capas
    return _CAPAS


def _qa_json_antes_despues(nombre: str, args: dict, ruta: str):
    """(viejo, nuevo) del qa.json tras esta escritura: dicts, None (no existe / se borra) o ILEGIBLE. ('?', '?') si
    no se puede simular la edicion."""
    m = _qacan()
    p = Path(ruta)
    try:
        viejo_txt = p.read_text(encoding="utf-8-sig").replace("\r\n", "\n") if p.is_file() else ""
    except OSError:
        return "?", "?"
    viejo = m.parsear(viejo_txt) if viejo_txt else None
    if RE_HERRAMIENTA_BORRA.search(nombre):
        return viejo, None
    contenido = next((args[k] for k in ("Content", "CodeContent", "content", "code") if isinstance(args.get(k), str)), None)
    if contenido is not None:
        nuevo_txt = viejo_txt + contenido if args.get("Append") is True else contenido
    else:
        trozos = [args] + [t for k in CLAVES_EDIT_LISTA if isinstance(args.get(k), list)
                           for t in args[k] if isinstance(t, dict)]
        con_lineas = any(str(k).lower() in ("startline", "endline") for t in trozos for k in t)
        nuevo_txt = m.aplicar_edicion(viejo_txt, _pares_edicion(args), con_lineas)
        if nuevo_txt is None:
            return "?", "?"
    return viejo, m.parsear(nuevo_txt)


def regla_capas_01_02(nombre: str, args: dict, comando: str, ruta: str, perm: bool) -> tuple[str, str]:
    """('deny', mensaje) o ('', ''). Ver el comentario de arriba."""
    escribe_tool = bool(RE_ESCRIBIR.search(nombre) or RE_HERRAMIENTA_BORRA.search(nombre))
    mueve_tool = bool(re.search(r"(?i)move|rename|copy", nombre))
    if escribe_tool or mueve_tool:
        rutas = [ruta] + [v for k, v in args.items()
                          if isinstance(v, str) and len(v) < 400 and re.search(r"(?i)path|file|target|dest|src|source|dir|name", k)]
        for r in rutas:
            n = re.split(r"[\\/]", (r or "").strip().strip("\"'"))[-1].lower()
            if n.startswith(".anteproyecto_aprobado"):  # 20/12 (Claude): sello del anteproyecto (T-100), igual que el del PRD
                return "deny", _capas().MSG_SELLO_ANTEPROYECTO
            if n.startswith(".prd_aprobado"):
                return "deny", _capas().MSG_SELLO_PRD
    limpio = RE_RUIDO_REDIR.sub(" ", comando) if comando else ""
    m_sello = re.search(r"(?i)\.(prd|anteproyecto)_aprobado", limpio) if limpio else None
    if m_sello and (
            RE_CMD_ESCRIBE.search(limpio) or RE_CMD_NUNCA_SOLO.search(limpio) or RE_CMD_ESCRIBE_CODIGO.search(limpio)):
        return "deny", (_capas().MSG_SELLO_ANTEPROYECTO if m_sello.group(1).lower() == "anteproyecto" else _capas().MSG_SELLO_PRD)
    if not (ruta and RE_ESCRIBIR.search(nombre) or ruta and RE_HERRAMIENTA_BORRA.search(nombre)) or perm:
        return "", ""
    try:
        c = _capas()
        if _qacan().es_qa_json(ruta) and qa_json_real(ruta):
            viejo, nuevo = _qa_json_antes_despues(nombre, args, ruta)
            cambio = c.cambio_tamano(viejo, nuevo) if viejo != "?" else ""
            if cambio:
                return "deny", c.MSG_TAMANO.format(cambio=cambio)
        if RE_ESCRIBIR.search(nombre) and not RE_HERRAMIENTA_BORRA.search(nombre):
            raiz = proyecto_real_de(ruta)
            if raiz and c.es_codigo_app(ruta, raiz):
                arreglo = bool(RE_EDITA_TROZO.match(nombre or "")) and Path(ruta).is_file()  # 15/12: proyecto ya empezado
                msg = c.freno(raiz, arreglo)
                if msg:
                    return "deny", msg
    except Exception as ex:
        apuntar({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "evento": "PreToolUse", "decision": "capas_error",
                 "motivo": f"regla_capas_01_02: {ex.__class__.__name__}: {str(ex)[:100]}"})
    return "", ""


# 20/12 (Claude, modos de trabajo): FRENO TICKET. En un repo en modo ticket (trabajo en el repo de un cliente o de un
# tercero) Nova no crea dentro AGENTS.md, PLANO.md, ESTADO.md, ESTADO_PROYECTO.md ni nada bajo docs/: eso va a la ficha
# local (<proyectos>/<nombre>/). Pasa si el archivo ya existe (editarlo) o si esta en .git/info/exclude del repo.
# Un fallo aqui nunca bloquea (se apunta). Respeta el permiso del usuario (perm) igual que regla_capas_01_02.
TICKET_NOMBRES_NOVA = ("agents.md", "plano.md", "estado.md", "estado_proyecto.md")


def _excluido_en_git(raiz, rel: str) -> bool:
    """True si 'rel' (ruta relativa con /) aparece en <gitdir comun>/info/exclude (patron literal, nombre, carpeta o glob)."""
    import fnmatch

    import nova_reales

    cfg = nova_reales._config_de(Path(str(raiz)))
    if not cfg:
        return False
    exc = cfg.parent / "info" / "exclude"
    if not exc.is_file():
        return False
    partes = rel.split("/")
    candidatos = ["/".join(partes[:i]) for i in range(1, len(partes) + 1)]  # docs, docs/x, docs/x/y.md
    for linea in exc.read_text(encoding="utf-8", errors="replace").splitlines():
        pat = linea.strip()
        if not pat or pat.startswith(("#", "!")):
            continue
        pat = pat.lstrip("/")
        pat_d = pat.rstrip("/")
        for c in candidatos:
            if fnmatch.fnmatch(c.lower(), pat_d.lower()):
                return True
        if "/" not in pat_d and fnmatch.fnmatch(partes[-1].lower(), pat_d.lower()):
            return True
    return False


def regla_ticket_archivos_nova(nombre: str, args: dict, comando: str, ruta: str, perm: bool) -> tuple[str, str]:
    """('deny', mensaje) o ('', ''). Ver el comentario de arriba."""
    if perm or not ruta or not RE_ESCRIBIR.search(nombre) or RE_HERRAMIENTA_BORRA.search(nombre):
        return "", ""
    try:
        if Path(ruta).exists():
            return "", ""
        if str(AQUI) not in sys.path:
            sys.path.insert(0, str(AQUI))
        import nova_reales

        raiz = nova_reales.raiz_git(ruta)
        if not raiz or nova_reales.modo_de(str(raiz)) != "ticket":
            return "", ""
        rel = os.path.relpath(ruta, str(raiz)).replace("\\", "/")
        if rel.startswith(".."):
            return "", ""
        partes = rel.split("/")
        nuestro = partes[-1].lower() in TICKET_NOMBRES_NOVA or (len(partes) > 1 and partes[0].lower() == "docs")
        if not nuestro or _excluido_en_git(raiz, rel):
            return "", ""
        ficha = "<proyectos>/<nombre>/"
        try:
            pn = _capas()._dir_proyecto_nova(raiz)
            if pn is not None:
                ficha = str(pn) + os.sep
        except Exception:
            pass
        return "deny", (f"MODO TICKET: nada nuestro dentro del repo del cliente. Ponlo en la ficha local ({ficha}) o, si "
                        "tiene que estar en la carpeta, anadelo antes a .git/info/exclude.")
    except Exception as ex:
        apuntar({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "evento": "PreToolUse", "decision": "ticket_error",
                 "motivo": f"regla_ticket_archivos_nova: {ex.__class__.__name__}: {str(ex)[:100]}"})
    return "", ""


# 15/12 (Claude, leccion nova-008 de aprendido.jsonl, x7; OK del usuario): PYTHON COMPLEJO EN UNA LINEA DE POWERSHELL.
# "python -c" con comillas anidadas, ">", "|" o varias sentencias rompe el parseo de PowerShell (o choca con otras
# reglas del hook) y Nova lo repetia a ciegas. Se frena ANTES de ejecutar y se le da la forma buena. Un "-c" sencillo
# (una sentencia, sin comillas de su mismo tipo dentro, sin > ni |) pasa: que no estorbe.
RE_PY_DASH_C = re.compile(
    r"(?i)(?:\$env:NOVA_PYTHON|nova_python|python[\w.]*|(?<![\w.\\/-])py(?:\.exe)?)[\"']?\s+"
    r"(?:-(?!c(?:\s|$))[A-Za-z]\w*(?:\s+(?![-\"'])\w+)?\s+)*-c(?=\s)\s*")
MSG_PYTHON_C = (
    "PYTHON EN UNA LINEA (leccion nova-008, x7): ese python -c lleva {motivos} y en PowerShell se rompe (o choca con "
    "el hook). Hazlo asi: (1) script temporal en tu scratch (write_file <scratch>\\tmp_<algo>.py y luego "
    "& $env:NOVA_PYTHON \"<scratch>\\tmp_<algo>.py\"), o (2) here-string por la entrada: @' + salto de linea + el codigo "
    "+ salto de linea + '@ | & $env:NOVA_PYTHON -   (el '@ de cierre al principio de su linea). Un python -c sencillo "
    "(una sentencia, sin comillas anidadas, sin > ni |) si pasa.")


def _codigo_python_c(resto: str) -> tuple[str, str]:
    """(codigo, comilla) del argumento de -c. Cierra en la primera comilla del mismo tipo que NO va escapada (\\ o `)
    y va seguida de fin, espacio, ; o |. Sin comillas: solo la primera palabra."""
    if not resto:
        return "", ""
    q = resto[0]
    if q not in "\"'":
        return re.split(r"\s", resto, maxsplit=1)[0], ""
    i = 1
    while i < len(resto):
        if resto[i] == q and resto[i - 1] not in "\\`" and (i + 1 == len(resto) or resto[i + 1] in " \t\r\n;|)"):
            return resto[1:i], q
        i += 1
    return resto[1:], q


def python_c_complejo(comando: str) -> str:
    """Motivo (texto) si el comando lleva un 'python -c' complejo; '' si no lleva -c o es sencillo."""
    m = RE_PY_DASH_C.search(comando or "")
    if not m:
        return ""
    codigo, q = _codigo_python_c(comando[m.end():])
    motivos = []
    if (q and q in codigo) or ("'" in codigo and '"' in codigo):
        motivos.append("comillas anidadas")
    if ">" in codigo or "|" in codigo:
        motivos.append("'>' o '|' dentro del codigo")
    if ";" in codigo or "\n" in codigo:
        motivos.append("varias sentencias")
    return ", ".join(motivos)


# 15/12 (Claude, leccion nova-007 de aprendido.jsonl; OK del usuario): REINTENTO TRAS UN NO. Si el hook ya denego en esta
# conversacion escribir o tocar por comando una ruta protegida (zona blindada, carpeta protegida o sello del QA) y Nova
# vuelve a por ella (igual o por otra via: run_command, Copy-Item, un script...), se frena y se le dice que pida el
# cambio. Leer con read_file/view sigue libre; EJECUTAR el script (python <ruta>) no es tocarlo. El permiso del usuario
# ("te doy permiso") lo levanta. Estado: ESTADO, clave "denegadas:<conv>" (ultimas 20 rutas, como "creados:").
RE_MOTIVO_PROTEGIDO = re.compile(r"ZONA BLINDADA|BLINDADO:|[Cc]arpeta protegida|SELLO DEL QA")
MAX_DENEGADAS = 20
MAX_CONVS_DENEGADAS = 30
RE_INTERPRETE_ANTES = re.compile(r"(?i)(python[\w.]*|(?<![\w.\\/-])py(?:\.exe)?|uv\s+run|nova_python)[\"']?\s+(?:-[\w-]+\s+)*[\"']?$")
MSG_REINTENTO = (
    "REINTENTO TRAS UN NO (leccion nova-007): el hook ya te denego en esta conversacion tocar {n} (ruta protegida) y "
    "ahora vuelves a por ella{via}. No lo reintentes ni lo rodees con otra herramienta: pide el cambio al usuario o a "
    "Claude, o que el usuario te escriba 'te doy permiso'. Para LEER ese archivo usa read_file (leer si puedes).")


def rutas_protegidas_de(nombre: str, args: dict) -> list[str]:
    """Rutas protegidas que toca esta llamada (la de la herramienta de escribir/borrar y las del comando)."""
    rutas = []
    ruta = ruta_de(args)
    if ruta and (RE_ESCRIBIR.search(nombre) or RE_HERRAMIENTA_BORRA.search(nombre)):
        rutas.append(ruta)
    comando = str(args.get("CommandLine") or args.get("command") or "")
    for m in RE_RUTA_EN_CMD.finditer(comando):
        r = next(g for g in m.groups() if g)
        if es_freno(r) or protegida_para(r.strip(), "charla"):
            rutas.append(r)
    return list(dict.fromkeys(_norm(r) for r in rutas if r.strip()))


def apuntar_denegadas(conv: str, rutas: list[str]) -> None:
    if not (conv and rutas):
        return
    estado = leer_json(ESTADO, {})
    clave = "denegadas:" + conv
    previas = [r for r in estado.pop(clave, []) if r not in rutas]
    estado[clave] = (previas + rutas)[-MAX_DENEGADAS:]  # al final = la conversacion mas reciente
    claves = [k for k in estado if k.startswith("denegadas:")]
    for k in claves[:-MAX_CONVS_DENEGADAS]:
        estado.pop(k, None)
    try:
        ESTADO.write_text(json.dumps(estado), encoding="utf-8")
    except OSError:
        pass


def _cola_ruta(r: str, n: int = 2) -> str:
    partes = [x for x in r.split("\\") if x]
    return "\\".join(partes[-n:]) if len(partes) > n else ""


def freno_reintento(conv: str, nombre: str, args: dict) -> str:
    """Motivo del freno si esta llamada vuelve a por una ruta protegida ya denegada en esta conversacion."""
    if not conv or permiso_usuario(conv):
        return ""
    previas = leer_json(ESTADO, {}).get("denegadas:" + conv) or []
    if not previas:
        return ""
    ruta = ruta_de(args)
    if ruta and (RE_ESCRIBIR.search(nombre) or RE_HERRAMIENTA_BORRA.search(nombre)) and _norm(ruta) in previas:
        return MSG_REINTENTO.format(n=Path(ruta).name, via="")
    comando = str(args.get("CommandLine") or args.get("command") or "")
    if not comando:
        return ""
    cmd = comando.replace("/", "\\").lower()
    for d in previas:
        enteras = []  # tramos donde sale la ruta entera (su cola no se vuelve a mirar ahi dentro)
        for aguja in (d, _cola_ruta(d)):
            if not aguja:
                continue
            pos = cmd.find(aguja)
            while pos >= 0:
                if aguja == d:
                    enteras.append((pos, pos + len(d)))
                    ini = pos
                elif any(a <= pos < b for a, b in enteras):
                    pos = cmd.find(aguja, pos + 1)
                    continue
                else:  # ruta relativa: desde donde empieza su palabra (.\nova_core\x.py, "nova_core\x.py")
                    ini = max(cmd.rfind(c, 0, pos) for c in " \t\"'`;|&(=") + 1
                antes = re.split(r";|&&|\n|\|", cmd[:ini])[-1]
                if not RE_INTERPRETE_ANTES.search(antes):  # ejecutar el script no es tocarlo
                    return MSG_REINTENTO.format(n=Path(d).name, via=" por terminal (run_command)")
                pos = cmd.find(aguja, pos + 1)
    return ""


def regla_contenido(nombre: str, args: dict, conv: str = "", modo: str = "charla", pedido: str = "") -> tuple[str, str]:
    """Reglas sobre lo que hace la herramienta (archivos, comandos). modo: charla | encargo | total."""
    # 30/11: AUTOPROTECCION DEL HOOK, lo primero y sin permiso que valga (ver autoproteccion_hook)
    dec_hook, mot_hook = autoproteccion_hook(nombre, args)
    if dec_hook:
        return dec_hook, mot_hook
    ruta = ruta_de(args)
    p = Path(ruta) if ruta else None
    # 30/11: $env:USERPROFILE, $HOME, %USERPROFILE% y ~/ se ven como la ruta real en TODAS las reglas de abajo
    comando = _expandir_casa(str(args.get("CommandLine") or args.get("command") or ""))
    # 17/11 ZONA BLINDADA: los hooks, config\ y el Doctor no los cambia Nova por su cuenta (ni escribir ni borrar).
    # 22/11: con permiso EXPLICITO del usuario en su mensaje si (ver permiso_usuario); el nucleo con un clic.
    perm = permiso_usuario(conv)
    via_permiso = False
    dec_qa, msg_qa = regla_qa_candado(nombre, args, comando, ruta, conv, perm, pedido)  # 14/12 (Claude, QA ligero)
    if dec_qa:
        return dec_qa, msg_qa
    dec_a, msg_a = regla_automatizaciones(nombre, args, comando, ruta, perm)  # 15/12 (Claude, A0 automatizaciones)
    if dec_a:
        return dec_a, msg_a
    dec_c, msg_c = regla_capas_01_02(nombre, args, comando, ruta, perm)  # 15/12 (Claude, F1 7 capas)
    if dec_c:
        return dec_c, msg_c
    dec_t, msg_t = regla_ticket_archivos_nova(nombre, args, comando, ruta, perm)  # 20/12 (Claude, modos: freno ticket)
    if dec_t:
        return dec_t, msg_t
    if (RE_ESCRIBIR.search(nombre) or RE_HERRAMIENTA_BORRA.search(nombre)) and ruta and es_freno(ruta):
        if perm and not intocable(ruta):
            if es_nucleo(ruta):
                return "force_ask", MSG_NUCLEO.format(n=Path(ruta).name)
            via_permiso = True
        else:
            return "deny", (f"{Path(ruta).name} es parte de tu ZONA BLINDADA (hooks, config o Doctor): no lo cambias tu "
                            "por tu cuenta." + ("" if intocable(ruta) else MSG_PIDE_PERMISO))
    # 14/12 (Claude, QA ligero): "2>&1" / "2>$null" no escriben ningun archivo; y ejecutar qa.py (python ...\qa\qa.py) no es
    # editarlo: sin esto, correr el QA con 2>&1 chocaba con la zona blindada.
    cmd_zb = RE_RUIDO_REDIR.sub(" ", comando) if comando else ""
    if comando and (RE_CMD_ESCRIBE.search(cmd_zb) or RE_CMD_NUNCA_SOLO.search(cmd_zb)):
        for m in RE_RUTA_EN_CMD.finditer(comando):
            r_cmd = next(g for g in m.groups() if g)
            if es_freno(r_cmd) and ejecuta_script_qa(comando, m.start(), r_cmd):
                continue
            if es_freno(r_cmd):
                if perm and not intocable(r_cmd):
                    if es_nucleo(r_cmd):
                        return "force_ask", MSG_NUCLEO.format(n=Path(r_cmd).name)
                    via_permiso = True
                    continue
                return "deny", ("Ese comando toca tu ZONA BLINDADA (hooks, config o Doctor): no lo cambias tu por tu "
                                "cuenta." + ("" if intocable(r_cmd) else MSG_PIDE_PERMISO))
    # 09/11 (Claude): el permiso de pago de Brave solo lo da el usuario. Nova no lee la clave ni llama a /pase_pago.
    if freno_pago(ruta, comando, args):
        return "deny", (
            "El permiso de pago de Brave solo lo da el usuario escribiendo 'autorizo el pago'. Nova no toca esa "
            "clave ni llama a /pase_pago."
        )
    if lleva_clave(nombre, args, comando):
        return "deny", MSG_CLAVE
    # 22/11 (Claude, el usuario: "le deje una ventana de Brave para que trabaje en segundo plano y yo miro YouTube"): sin
    # args.tabId la extension actua en la pestana ACTIVA de la ultima ventana que toco el usuario (su YouTube).
    if comando and RE_PUENTE_EXECUTE.search(comando):
        accion = RE_ACCION_PUENTE.search(comando)
        if accion and accion.group(1).lower() in ACCIONES_EN_PAGINA and not re.search(r"(?i)tabId", comando):
            return "deny", (f"PUENTE DE BRAVE SIN tabId: '{accion.group(1)}' actuaria en la pestana que el usuario este "
                            "mirando (p. ej. su YouTube), no en la tuya. Haz LIST_TABS una vez, apunta el id de tu "
                            "pestana y manda SIEMPRE \"args\":{\"tabId\":<id>, ...} en cada accion.")
        # 20/12 (Claude, el usuario: "solo el pago frena; lo demas, que pregunte"): la extension contesta ASK_USUARIO en los
        # pasos de compra (checkout, "Realizar pedido" del carrito...). Nova repite con preguntado:true y aqui el usuario
        # da el OK con un clic. El boton que cobra sigue en la extension (solo con 'autorizo el pago').
        if RE_PREGUNTADO_PUENTE.search(comando):
            return "force_ask", ("PASO DE COMPRA EN BRAVE (no es el pago): Nova quiere dar un paso del checkout o pulsar un "
                                 "boton que lleva a comprar. Mira la accion de abajo y aprueba solo si es lo que pediste. "
                                 "El boton que cobra seguira pidiendo 'autorizo el pago'.")
    # 17/11 (el usuario: "¿choca con GitGuardian? que no pueda hacer push con api keys o contrasenas sueltas"): antes de
    # cada git commit / git push se mira LO QUE VA A SALIR. Clave o .env dentro -> bloqueado, en TODOS los modos.
    if comando and RE_GIT_SUBE.search(comando):
        fuga = secretos_en_git(comando, args)
        if fuga:
            return "deny", (f"GIT CON SECRETOS: {fuga}. Eso acabaria publicado en GitHub. Saca la clave del archivo "
                            "(leela con os.environ / el cofre), anade el archivo a .gitignore, quitalo del commit "
                            "(git restore --staged <archivo>) y vuelve a intentarlo.")
    # v3.4: en proyectos de TRABAJO (AGENTS.md **Tipo:** trabajo) solo se sube la rama asignada
    freno = freno_trabajo(comando, args) if comando else ""
    if freno:
        return "deny", freno
    # 02/12 (Claude, a pedido del usuario): puerta de auditoria antes de publicar (DESPUES de secretos y del freno de trabajo)
    if comando:
        sin_auditoria = puerta_auditoria(comando, args)
        sin_qa_n2 = puerta_qa_n2(comando, args)  # 14/12 (Claude, QA fase 2): apagada por defecto ("qa_puerta_n2")
        sin_prod = puerta_produccion(comando, args)  # 16/12 (Claude, kit de produccion): checklist antes de publicar en produccion
        if sin_auditoria or sin_qa_n2 or sin_prod:
            return "force_ask", " | ".join(x for x in (sin_auditoria, sin_qa_n2, sin_prod) if x)
        # 02/12 (Claude, a pedido del usuario): paquetes que no existen / recien creados (slopsquatting)
        dec_paq, msg_paq = freno_paquetes(comando)
        if dec_paq:
            return dec_paq, msg_paq
    # 17/11 (el usuario: "o hacer de la bd un DELETE/UPDATE sin WHERE"): una orden de base de datos que borra o reescribe
    # la tabla ENTERA se pregunta siempre (como DROP/TRUNCATE).
    texto_sql = comando + " " + (json.dumps(args, ensure_ascii=False) if RE_HERRAMIENTA_SQL.search(nombre) else "")
    sql_mala = sql_sin_where(texto_sql)
    if sql_mala:
        return "force_ask", (f"BASE DE DATOS SIN WHERE: '{sql_mala[:120]}' afectaria a TODAS las filas de la tabla. "
                             "el usuario tiene que confirmarlo (o anade un WHERE).")
    # 09/11 (Claude): en el sandbox de Antigravity el atajo python/py de Windows falla ("El sistema no tiene acceso al
    # archivo") y Nova se pasaba 10 intentos probando node, typst, Edge... Se frena al primero con la ruta buena.
    # 09/11 tarde: Antigravity a veces manda el comando envuelto en comillas ("python x.py") y la regla no lo veia
    cmd_limpio = comando.strip()
    if len(cmd_limpio) > 1 and cmd_limpio[0] == cmd_limpio[-1] == '"':
        cmd_limpio = cmd_limpio[1:-1].strip()
    if cmd_limpio and RE_PYTHON_ATAJO.search(cmd_limpio):
        # 26/11 (prueba full stack del director): el mensaje solo decia NOVA_PYTHON y para el codigo de un PROYECTO eso
        # falla (el Python de Nova no tiene sus librerias: FastAPI, etc.). Ahora explica los dos casos.
        return "deny", (
            "En el sandbox de Antigravity 'python'/'py' a secas NO funciona. Repitelo segun lo que sea: "
            f'HERRAMIENTA de Nova (estudio.py, revisar.py, nova_*.py...) -> & "{PYTHON_NOVA}" "<script>" ... '
            "(es <PYTHON> en GEMINI.md) · codigo de un PROYECTO (sus tests, su app) -> uv run --with-requirements "
            "requirements.txt python ... (en su carpeta; nunca pip en el Python de Nova)."
        )
    # 19/12 (ARREGLO 6): python con RUTA que no es el de nova_env ni un venv del proyecto
    if cmd_limpio:
        py_ajeno = python_con_ruta_ajeno(cmd_limpio)
        if py_ajeno:
            return "deny", (
                f"Ese python ({py_ajeno[-70:]}) no es el de Nova: en el sandbox solo vale el de nova_env. Repitelo segun lo que sea: "
                f'HERRAMIENTA de Nova (nova_*.py, tests de nova_core...) -> & $env:NOVA_PYTHON "<script>" ... (o & "{PYTHON_NOVA}") · '
                "codigo de un PROYECTO -> `uv run --with <paquete> python ...` / `uv run --with-requirements requirements.txt python ...` "
                "(o el .venv del propio proyecto). Si falta un paquete (p. ej. pytest) en nova_env, NO lo instales con pip ni "
                "uses el Python del sistema: pidele permiso al usuario."
            )
    # 09/11 tarde (web del cafe): "C:\Users\Ana Maria\...\python.exe" SIN comillas -> PowerShell no ejecuta
    # NADA y no da error (salida vacia, codigo 0). Nova creyo que nova_tarea.py habia fallado y escribio la web desde
    # la nube (372 lineas). Se frena aqui con la forma buena.
    if cmd_limpio and RE_RUTA_ESPACIO_SIN_COMILLAS.search(cmd_limpio):
        return "deny", (
            "La ruta del programa tiene espacios y va SIN comillas: asi PowerShell no ejecuta nada y no avisa "
            f'(parece que termino bien, pero no corrio). Repitelo asi: & "{PYTHON_NOVA}" "<script>" <args> '
            "(con & delante y la ruta entre comillas)."
        )
    if cmd_limpio:  # 15/12 (leccion nova-008): python -c complejo en una linea -> script en scratch o here-string
        motivos_c = python_c_complejo(cmd_limpio)
        if motivos_c:
            return "deny", MSG_PYTHON_C.format(motivos=motivos_c)
    # 11/11 (Claude) BLINDAJE: cuando algo falla Nova no improvisa arreglos en el equipo.
    # 29/11 (Claude, HALTER): copiar un informe de su carpeta temporal a su proyecto en Drive (una carpeta de Drive) se
    # bloqueaba igual. El peligro real es saltarse el sync: copiar DESDE el Antigravity de Drive o HACIA la casa de Nova
    # (.gemini). Copiar entre carpetas de proyectos de Drive es trabajo normal.
    if cmd_limpio and RE_COPIA_DE_DRIVE.search(cmd_limpio) and copia_salta_sync(cmd_limpio):
        return "deny", (
            "No copies archivos de Nova a mano desde otra carpeta o nube: las mejoras llegan con /actualizar-nova. "
            "Si falta algo, ejecuta el Doctor (<PYTHON> \"<NOVA_HOME>/antigravity/scripts/nova_doctor.py\" --reparar) "
            "y cuentale al usuario su ultima linea."
        )
    # v3.2 Nova Sync: los borrados masivos (--forzar) y desconectar los decide el usuario en una terminal, no Nova
    if cmd_limpio and re.search(r"(?i)nova_sync(_pedir|_git)?\.py\b.*(--forzar|\bdesconectar\b)", cmd_limpio):
        return "deny", (
            "Forzar borrados masivos o desconectar Nova Sync lo decide el usuario: dile que lo ejecute el en una "
            "terminal si de verdad lo quiere. Tu usa nova_sync_pedir.py bajar|subir|espejo|estado|configurar."
        )
    if cmd_limpio and re.search(r"(?i)nova_sync(_pedir|_git)?\.py\b.*\bresolver\b", cmd_limpio):
        return "force_ask", ("SYNC: dos equipos cambiaron el mismo archivo y Nova va a quedarse con una de las dos versiones (la "
                             "otra se guarda en la copia). Aprueba solo si es la que has elegido.")
    # v4: lo que se queda puesto al iniciar sesion es configuracion del equipo: lo pone el usuario
    if cmd_limpio and (re.search(r"(?i)nova_(sesion|lanzar)\.py\b.*(--instalar|--al-iniciar)\b", cmd_limpio)
                       or re.search(r"(?i)registrar_nocturno\.py\b(?!.*--simular)", cmd_limpio)):
        return "force_ask", "Esto deja un programa de Nova puesto en el inicio de tu equipo. Aprueba solo si lo has pedido (se quita con --quitar)."
    if cmd_limpio and re.search(r"(?i)nova_automatizaciones\.py\b.*\b(poner|quitar)\b", cmd_limpio):
        return "force_ask", ("AUTOMATIZACION: esto pone o quita conversaciones de Nova que se abren solas y gastan cuota. Aprueba solo si lo has "
                             "pedido. Al ponerla queda en pausa: la activas tu en el panel de Automatizaciones.")
    if cmd_limpio and re.search(r"(?i)nova_estructura\.py\b.*--ordenar\b", cmd_limpio):
        return "force_ask", ("ORDENAR: esto aparta de la carpeta de Nova todo lo que no es suyo ni de Antigravity (a antigravity/backups; "
                             "no borra). Mira antes la lista (sin --ordenar) y aprueba solo si nada de eso es tuyo.")
    if cmd_limpio and re.search(r"(?i)nova_trabajo\.py\b.*\b(elegir|migra)\b(?!.*--simula\b)", cmd_limpio):
        return "force_ask", ("CARPETA DE TRABAJO: esto cambia donde guarda Nova tu trabajo o lo lleva alli (con copia de lo que habia). "
                             "Aprueba solo si lo has pedido.")
    # v3.2 Pack de voz: la licencia de las voces (LICENCIA_VOCES.md) la acepta el USUARIO, nunca Nova por el
    consentido = False
    try:  # el usuario escribio "acepto la licencia de las voces" hace menos de 30 min (lo apunta nova_hook_turno.py)
        consentido = time.time() - json.loads((AQUI / ".voces_licencia_usuario.json").read_text(encoding="utf-8"))["fecha"] < 1800
    except (OSError, ValueError, KeyError):
        pass
    if cmd_limpio and (
        re.search(r"(?i)\bACEPTO\b", cmd_limpio) and re.search(r"(?i)voz_clon|instalar\.(ps1|sh)", cmd_limpio)
        or re.search(r"(?i)-{1,2}aceptado\b", cmd_limpio) and re.search(r"(?i)voz_clon", cmd_limpio) and not consentido
        or re.search(r"(?i)licencia_voces_aceptada", cmd_limpio)
    ):
        return "deny", (
            "La licencia de las voces Ayla y Marina la acepta el usuario en persona: ensenale el resumen de LICENCIA_VOCES.md "
            "y pidele que escriba en el chat 'acepto la licencia de las voces'. Entonces podras instalar el pack."
        )
    # G2b (17/11): "& ...\\instalar.ps1" lo bloquea la Execution Policy de Windows -> el comando EXACTO
    if (
        cmd_limpio
        and re.search(r"(?i)voz_clon[\\/]+instalar\.ps1", cmd_limpio)
        and not re.search(r"(?i)-(ExecutionPolicy|ep)\s+Bypass", cmd_limpio)
    ):
        return "deny", (
            "En Windows el instalador de la voz se lanza SIEMPRE asi (si no, Windows lo bloquea): powershell "
            "-ExecutionPolicy Bypass -File \"<NOVA_HOME>\\antigravity\\herramientas\\voz_clon\\instalar.ps1\" -Aceptado "
            "(-Aceptado solo si el usuario escribio 'acepto la licencia de las voces'). Si se lo das al usuario, dale "
            "ese comando exacto, nunca '& instalar.ps1'."
        )
    if (
        cmd_limpio
        and RE_PIP_INSTALA.search(cmd_limpio)
        and (RE_PIP_EN_NOVA.search(cmd_limpio) or not RE_VENV_PROYECTO.search(cmd_limpio))
    ):
        return "deny", (
            "Las librerias de Nova las instala el Doctor en su Python propio (nova_core\\requisitos_nova.txt), "
            "no tu con pip. Ejecuta el Doctor (<PYTHON> \"<NOVA_HOME>/antigravity/scripts/nova_doctor.py\" --reparar); "
            "si falta una libreria nueva, diselo al usuario para que lo reporte con /reportar-fallo. Para un PROYECTO: "
            "si esta en una carpeta sincronizada (Google Drive, OneDrive, iCloud, Dropbox), "
            "uv run --with-requirements requirements.txt <comando> (sin .venv dentro: tarda minutos); si no, "
            "su propio .venv."
        )
    # 17/11 (el usuario): GitHub SIN reglas especiales: Nova edita, commitea y sube como un agente autonomo (la regla de
    # "ramas de otras personas" se probo y se quito el mismo dia). Lo destructivo de git (push --force, reset --hard,
    # clean -f) sigue preguntando abajo, como cualquier borrado.
    # Documentos para el usuario: a documentos_generados\<proyecto>, nunca a scratch (regla de la ley 6; solo en CHARLA)
    texto_args = ruta + " " + comando
    if modo == "charla" and RE_DOC_EN_SCRATCH.search(texto_args) and (RE_ESCRIBIR.search(nombre) or comando):
        return "deny", (
            "Los documentos (PDF, Word, Excel, PowerPoint) van a la carpeta de documentos (antigravity\\documentos_generados\\"
            "<proyecto>\\; ruta exacta: python antigravity\\scripts\\nova_rutas.py), no a scratch. Usa el redactor por tipos: <PYTHON> <NOVA_HOME>\\nova_core\\redactar.py "
            "nuevo --guion <guion.json> --carpeta <proyecto>  (tipos: redactar.py tipos)"
        )
    if (
        comando
        and RE_CMD_SECRETO.search(comando)
        and not re.search(r"(?i)\.py\b|\bnode\b|\.mjs\b|\bnpm\b", comando)
    ):
        return "force_ask", (
            "AVISO CLAVES: ese comando muestra claves (vault, .env, credenciales) y su contenido viajara a los "
            "servidores del modelo. Solo si el usuario lo ha pedido expresamente."
        )
    if comando and RE_CMD_ESCRIBE.search(cmd_zb):  # 14/12: sin el ruido "2>&1" / "2>$null" (no escribe nada)
        for trozo in re.findall(
            r"[A-Za-z]:\\[^\"'|;&<>]+|(?<![\w.:/])/(?:Users|home|Volumes|root|private|var|opt)/[^\"'|;&<>\s]+|~[\\/][^\"'|;&<>\s]+", comando
        ):
            if protegida_para(trozo.strip(), modo):
                if perm and not intocable(trozo):
                    via_permiso = True
                    continue
                return "deny", (
                    f"Comando que escribe en una carpeta protegida ({trozo.strip()[:120]}). "
                    "Nova no escribe ahi ni por terminal. Pideselo al usuario."
                )
    if comando and RE_PELIGROSO.search(comando):
        return (
            "force_ask",
            f"Comando destructivo: {comando[:160]}. el usuario tiene que confirmarlo.",
        )
    if RE_ESCRIBIR.search(nombre) and p:
        if protegida_para(ruta, modo):
            if perm and not intocable(ruta):
                via_permiso = True
            else:
                return (
                    "deny",
                    f"Carpeta protegida ({ruta}): Nova no escribe aqui." + ("" if intocable(ruta) else MSG_PIDE_PERMISO),
                )
        # 17/11: sus scripts/herramientas YA no son intocables: en ENCARGO/TOTAL los mejora con copia automatica; en
        # CHARLA se le pregunta al usuario (lo decide el bloque de modos de main()).
        if p.name.lower().startswith(".env"):
            # 14/12: .env.example/.sample/.template valen si solo llevan nombres con valores vacios o de ejemplo
            if RE_ENV_EJEMPLO_NOMBRE.match(p.name):
                textos_env = textos_nuevos(args)
                if textos_env and all(env_ejemplo_limpio(t) for t in textos_env):
                    pass
                else:
                    return "deny", ("En un .env.example solo van nombres de variables con valores vacios o de ejemplo "
                                    "(NOMBRE=, NOMBRE=<tu_valor>, NOMBRE=changeme). Las claves reales solo las toca el usuario.")
            else:
                return "deny", "Los .env y las claves solo los toca el usuario."
        sitio = sitio_no_permitido(p) if modo == "charla" and not via_permiso else ""
        if sitio:
            return "deny", sitio
        n = lineas_nuevas(args)
        # 09/11 tarde (Claude, a pedido del usuario): una WEB grande desde la nube ya no es un clic (se aprobaba sin leer:
        # cafe_especialidad 372 y 460 lineas). Es BLOQUEO salvo que el usuario dijera "escribelo tu" en su ultimo mensaje
        # (lo apunta nova_hook_turno.py en .autoriza_codigo.json); con permiso pasa sin clic.
        # 02/12 (Claude, T-31): la trampa de apretar la web en lineas larguisimas cuenta igual (1 linea = 120 car.)
        if p.suffix.lower() in EXT_WEB:
            n = max(n, caracteres_nuevos(args) // CAR_POR_LINEA)
        if p.suffix.lower() in EXT_WEB and n > MAX_LINEAS_NUBE:
            if autoriza_web(conv) or modo == "total":
                return "allow", ""
            if proyecto_en_estudio(p):
                # 06/12 (Claude, OK del usuario): ya esta dentro del estudio de diseno; no se le repite como se empieza
                return "deny", (
                    f"BLOQUEADO: {n} lineas de web ({p.name}) de una vez (limite {MAX_LINEAS_NUBE} por archivo). "
                    f"Parte el archivo en varios de {MAX_LINEAS_NUBE} lineas o menos (por ejemplo, estilos en varios .css y "
                    "secciones o scripts en varios archivos). NO lo apretes en lineas largas para colarlo (queda ilegible). "
                    "Solo si el usuario dice 'escribelo tu' puedes escribir un archivo mas grande."
                )
            return "deny", (
                f"BLOQUEADO: {n} lineas de web ({p.name}) de una vez (limite {MAX_LINEAS_NUBE} por archivo). "
                f'Las webs se hacen con el ESTUDIO DE DISENO: & "{PYTHON_NOVA}" "{WEB_DISENO}" diseno "<carpeta>" "<pedido>" y '
                "sigue sus pasos: los estilos van partidos en estudio/estilos/NN_*.css y las secciones en estudio/secciones/<id>.html "
                f"(cada archivo <= {MAX_LINEAS_NUBE} lineas, las escribes TU con Hydrogen) y 'estudio.py montar <carpeta>' "
                "une las secciones en index.html. NO lo apretes en lineas largas para colarlo (queda ilegible). "
                "Solo si el usuario dice 'escribelo tu' puedes escribir un archivo mas grande."
            )
        if modo == "charla" and p.suffix.lower() in EXT_CODIGO and n > MAX_LINEAS_NUBE:
            return "force_ask", (
                f"Nova va a escribir {n} lineas de codigo en {p.name} de una vez (limite {MAX_LINEAS_NUBE}). Mejor "
                "partirlo en varios archivos/modulos. El usuario decide si lo autoriza asi."
            )
    if RE_LEER.search(nombre) and p and RE_SECRETO.search(str(p)):
        return "force_ask", (
            f"AVISO CLAVES: {p.name} guarda claves y, si se lee, su contenido viajara a los servidores del "
            "modelo. Solo si el usuario lo ha pedido expresamente (los scripts las cargan solos en local)."
        )
    if RE_LEER.search(nombre) and p:
        # 26/11 noche (D2d): la salida de SU propio comando (steps\N\output.txt, tasks\task-N.log) no es un "documento"
        m_salida = RE_SALIDA_PROPIA.search(_norm(str(p)))
        if m_salida and conv and m_salida.group(1).lower() == re.sub(r"[^\w\-]", "", conv).lower():
            return "allow", ""
        if set(x.lower() for x in p.parts) & CARPETAS_BASURA:
            return "deny", (
                f"No se lee dentro de {', '.join(sorted(set(x.lower() for x in p.parts) & CARPETAS_BASURA))}: "
                "son dependencias o archivos generados. Busca en el codigo fuente del proyecto."
            )
        if p.suffix.lower() in EXT_PESADAS:
            return "deny", (
                f"{p.name} es un documento o archivo de datos: no se mete entero en la nube. Usa "
                "<PYTHON> <NOVA_HOME>\\nova_core\\resumir.py (o conversor.py) o busca con grep/rg."
            )
        try:
            kb = p.stat().st_size / 1024 if p.is_file() else 0
        except OSError:
            kb = 0
        # 26/11 (Claude, auditoria de Carbon): una IMAGEN no es texto: no tiene "rango de lineas" y en tokens cuesta lo
        # mismo pese 50 KB o 900 KB. El estudio web y la revision visual generan hojas de 200-600 KB que Nova TIENE que ver.
        if p.suffix.lower() in EXT_IMAGEN and kb <= MAX_KB_IMAGEN:
            return ("permiso_usuario", "") if via_permiso else ("allow", "")
        if p.suffix.lower() in EXT_IMAGEN:
            return "deny", (
                f"{p.name} pesa {kb / 1024:.1f} MB: demasiado para mandarla entera. Haz una copia reducida (max. 1600 px, "
                "JPG calidad 80, con PIL) en temporal\\ y lee esa."
            )
        if kb > MAX_KB and not rango_acotado(args):
            return "deny", (
                f"{p.name} pesa {kb:.0f} KB: no se lee entero. Lee solo un rango de lineas, busca con grep/rg "
                "o resumelo con resumir.py."
            )
    return ("permiso_usuario", "") if via_permiso else ("allow", "")


def rango_acotado(args: dict) -> bool:
    """06/12 (auditoria): read_file con StartLine y EndLine y como mucho MAX_LINEAS_RANGO lineas. Asi se puede leer un
    trozo de un archivo grande (las primeras 70 lineas de datos.js) sin mandarlo entero a la nube."""
    try:
        ini, fin = int(args.get("StartLine")), int(args.get("EndLine"))
    except (TypeError, ValueError):
        return False
    return 1 <= ini <= fin and fin - ini + 1 <= MAX_LINEAS_RANGO


# 09/11: freno anti-pago. 06/12 (auditoria, OK el usuario): el TEXTO que se escribe en un documento (.md, .txt...) ya no
# cuenta: un informe que nombra /pase_pago o nova_core\.algo no es una llamada ni una lectura. En codigo SI cuenta
# (un .py que llama a /pase_pago se podria ejecutar luego) y la ruta, el comando y el resto de argumentos siempre.
RE_FRENO_PAGO = re.compile(
    r"(?i)pase_pago|GRANT_PAYMENT_PASS|_permitirPago|(?<![\w\])])\.clave\b|nova_core[\\/]+\.[\w*?]")
# 20/12 (Claude): ".clave" solo cuenta si no va pegado a un nombre: `d.clave` o `config[r.clave]` en el
# codigo de un proyecto (columna "clave") no es la clave del pase; `*.clave` o ` .clave` si.
# 20/12 (Claude): antes "nova_core\*" a secas tambien frenaba; hoy freno 'Get-ChildItem nova_core\*brave*' (buscar el
# puente) con el aviso de 'autorizo el pago'. Ahora solo frena un comodin que de verdad pueda alcanzar .pase_pago.clave.
RE_COMODIN_NOVA_CORE = re.compile(r"""(?i)nova_core[\\/]+([^\s"'`\\/;|,()]*[*?\[][^\s"'`\\/;|,()]*)""")


def comodin_toca_clave(texto: str) -> bool:
    import fnmatch
    for m in RE_COMODIN_NOVA_CORE.finditer(texto or ""):
        if fnmatch.fnmatch(".pase_pago.clave", m.group(1).lower()):
            return True
    return False
EXT_TEXTO_DOC = {".md", ".txt", ".rst", ".markdown"}
CLAVES_CUERPO_DOC = {"content", "codecontent", "replacementcontent", "replacement", "target", "edits", "replacementchunks",
                     "chunks", "instruction", "description", "toolsummary"}


def freno_pago(ruta: str, comando: str, args: dict) -> bool:
    t = texto_freno_pago(ruta, comando, args)
    return bool(RE_FRENO_PAGO.search(t) or comodin_toca_clave(t))


def texto_freno_pago(ruta: str, comando: str, args: dict) -> str:
    resto = args
    if ruta and Path(ruta.strip().strip('"')).suffix.lower() in EXT_TEXTO_DOC and isinstance(args, dict):
        resto = {k: v for k, v in args.items() if str(k).lower() not in CLAVES_CUERPO_DOC}
    return ruta + " " + comando + " " + json.dumps(resto, ensure_ascii=False)


# ---------------------------------------------------------------- nivel verde: auto_approve (sin clic del usuario)
# Antigravity: "auto_approve" aprueba cuando el modo Default preguntaria, respetando las reglas de File Permissions.
# Solo comandos de LECTURA o de la piramide de Nova, y ediciones pequenas en proyectos. Lo demas sigue el modo Default.
RE_ENVOLTORIO = re.compile(
    r'(?is)^\s*(?:powershell(?:\.exe)?|pwsh)(?:\s+-\w+)*\s+-Command\s+(["\'])(.*)\1\s*$|^\s*cmd(?:\.exe)?\s+/[cC]\s+(["\']?)(.*)\3\s*$'
)
CMD_SEGUROS = [
    r"Test-Path\b",
    r"Get-ChildItem\b",
    r"(ls|dir|gci)\b",
    r"Get-Item\b",
    r"Get-ItemProperty\b",
    r"Resolve-Path\b",
    r"Get-Location\b",
    r"pwd\b",
    r"(Set-Location|cd|sl)\b",
    r"Get-Content\b",
    r"(cat|type|gc)\b",
    r"Select-String\b",
    r"(rg|grep|findstr)\b",
    r"Measure-Object\b",
    r"Select-Object\b",
    r"Sort-Object\b",
    r"Where-Object\b",
    r"Format-(Table|List)\b",
    r"Out-String\b",
    r"(Write-Output|Write-Host|echo)\b",
    r"Get-Command\b",
    r"where(\.exe)?\b",
    r"git\s+(?:-C\s+(?:\"[^\"]*\"|'[^']*'|\S+)\s+)?(status|diff|log|show|branch|rev-parse|remote|ls-files|add|commit|push|pull|fetch|clone|switch|checkout|init|stash|tag)\b",
    r"gh\s+(repo|pr|issue|release|auth|status|api|gist|run|workflow)\b",
    r"(python|py|python3)(\.exe)?\s+[^;|&]*?(nova_tarea|nova_secciones|nova_auditoria|nova_pipeline_local|resumir|conversor|orquestador|estudio)\.py\b",
    r"(python|py|node|npm|git|ollama)(\.exe)?\s+(--version|-V)\b",
    r"ollama\s+(list|ps)\b",
    r"node\s+\S*draw\.mjs\b",
    r"npm\s+run\s+(dev|build|test|lint|preview|typecheck)\b",
    r"New-Item\s+(-ItemType\s+Directory|-Type\s+Directory|.*-ItemType\s+Directory)",
    r"(mkdir|md)\b",
    r"(ForEach-Object|foreach|%)\s*\{",  # 26/11: solo lectura; lo de dentro de {} se revisa abajo (RE_ESCRIBE_EN_BLOQUE)
]
RE_CMD_SEGURO = re.compile(r"(?i)^\s*&?\s*(" + "|".join(CMD_SEGUROS) + r")")
# 26/11: "$(" solo se permite como $($var.Prop) dentro de un texto; cualquier otro $( puede ejecutar algo.
RE_PELIGRO_EN_SEGURO = re.compile(
    r"(?i)>|\|\s*(iex|Invoke-Expression|sh|bash|cmd|powershell)\b|Invoke-WebRequest|curl|wget|"
    r"\$\((?!\s*\$[\w.]+(\[[^\]]*\])?\s*\))|`"
)
# 26/11 (Claude): hueco cerrado. Antes "Get-ChildItem | Where-Object { Remove-Item $_ }" pasaba sin clic porque solo
# se miraba la primera palabra de cada trozo. Si hay un bloque { } con algo que escribe, borra o lanza: no es seguro.
RE_ESCRIBE_EN_BLOQUE = re.compile(
    r"(?i)\b(Remove|Set|New|Move|Copy|Rename|Stop|Start|Invoke|Clear|Export|Install|Uninstall|Restart|Add)-\w+|Out-File"
    r"|\b(del|rm|rd|ri|rmdir|mv|move|cp|copy|ren|kill|erase)\b|\[(System\.)?IO\.|WriteAll|\.Delete\(|\.Kill\("
)


def comando_seguro(comando: str) -> bool:
    m = RE_ENVOLTORIO.match(comando)
    if m:
        comando = m.group(2) if m.group(2) is not None else m.group(4)
    comando = re.sub(r"(?i)\s\d?>{1,2}\s*(?:\$null\b|&\d\b|/dev/null\b|nul\b)", " ", comando)  # 10/12: 2>&1, 2>$null no escriben
    if not comando.strip() or RE_PELIGRO_EN_SEGURO.search(comando):
        return False
    if "{" in comando and RE_ESCRIBE_EN_BLOQUE.search(comando):
        return False
    trozos = [t for t in re.split(r";|&&|\|\||\|", comando) if t.strip()]
    return all(RE_CMD_SEGURO.match(t) for t in trozos)


def nivel_verde(nombre: str, args: dict) -> bool:
    """True si la herramienta es segura y puede pasar sin clic (solo se llama si las reglas ya dieron 'allow')."""
    comando = str(args.get("CommandLine") or args.get("command") or "")
    if comando:
        return comando_seguro(comando)
    ruta = ruta_de(args)
    if RE_LEER.search(nombre):
        return True  # claves, pesados y basura ya se frenaron antes
    if RE_ESCRIBIR.search(nombre) and ruta:
        r = _w(Path(ruta))
        casa = _w(Path.home())
        fuera = (
            (not r.startswith(casa))
            or "\\appdata\\" in r
            or "\\.gemini\\" in r
            or r.startswith(casa + "\\.")
            or carpeta_sync_nube(r)
        )
        return not fuera and lineas_nuevas(args) <= MAX_LINEAS
    return False


# ------------------------------------------------------------------------------------------------------------------
# 17/11 (Claude, el usuario: "si le pedi la web, eso no necesita mi permiso; los permisos son para archivos de fuera
# del proyecto"): en un ENCARGO POR VOZ ([voz]) lo que Nova haga DENTRO de su zona de proyectos pasa sin preguntar.
# Zona = antigravity\scratch\ (donde Nova crea los proyectos) + las carpetas de trabajo de la conversacion, salvo que
# esas carpetas contengan la casa de Nova (nova_core, config, vault...). Lo destructivo/prohibido ya lo frenaron antes
# regla_contenido y las reglas de claves: aqui solo se quita el clic a lo normal y de dentro.
# ------------------------------------------------------------------------------------------------------------------
MIS_PROYECTOS = Path.home() / ".gemini" / "antigravity" / "scratch"
# tambien es "su sitio" en un encargo: los documentos que entrega y la ficha de cada proyecto
ZONAS_EXTRA = (Path.home() / ".gemini" / "antigravity" / "documentos_generados",
               Path.home() / ".gemini" / "antigravity" / "proyectos")
# Con NOVA_TRABAJO (el usuario guarda su trabajo en otra carpeta), esas carpetas cuentan igual que las locales.
ZONAS_DRIVE_SCRATCH: tuple = ()
ZONAS_DRIVE_EXTRA: tuple = ()
ZONAS_DRIVE_LECTURA: tuple = ()  # 08/12 (T-89): temporal y memoria viva en nova_trabajo
try:
    sys.path.insert(0, str(Path.home() / ".gemini" / "antigravity" / "scripts"))
    import nova_rutas as _nova_rutas
    _sc = _nova_rutas.scratch_dir(crear=False)
    ZONAS_DRIVE_SCRATCH = (_sc,) if _sc != MIS_PROYECTOS else ()
    ZONAS_DRIVE_EXTRA = tuple(z for z in (_nova_rutas.documentos_dir(crear=False), _nova_rutas.proyectos_dir(crear=False))
                              if z not in ZONAS_EXTRA)
    _tp = _nova_rutas.temporal_dir(crear=False)  # 08/12 (T-89): temporal en nova_trabajo
    _mv = _nova_rutas.memoria_viva_dir(crear=False)  # 08/12 (T-89): memoria viva en nova_trabajo
    ZONAS_DRIVE_LECTURA = tuple(z for z, loc in ((_tp, "temporal"), (_mv, "memory")) if z != Path.home() / ".gemini" / "antigravity" / loc)
    if _nova_rutas.trabajo_aparte():
        SEGURIDAD_SALIDAS = (_nova_rutas.documentos_dir(crear=False) / "seguridad", SEGURIDAD_SALIDA)
except Exception:  # sin nova_rutas: solo las locales
    pass
CASA_NOVA = Path.home() / ".gemini" / "nova_core"
GEMINI_DIR = Path.home() / ".gemini"  # sus reglas, skills y herramientas: LEERLAS siempre puede (las claves ya se frenan antes)
RE_RUTA_EN_CMD = re.compile(
    r'"([A-Za-z]:[\\/][^"]+)"|\'([A-Za-z]:[\\/][^\']+)\'|`([A-Za-z]:[\\/][^`]+)`|(?<![\w"\'`])([A-Za-z]:[\\/][^\s;|&"\'<>`]+)'
    # v3.3 macOS/Linux: rutas absolutas (/Users/..., /home/...) y con ~ (~/.gemini/...), con o sin comillas
    # v3.4: + rutas entre comillas invertidas (String.raw`C:\...` en node): antes se cortaban en el primer espacio
    r'|"((?:/|~/)[^"]+)"|\'((?:/|~/)[^\']+)\'|(?<![\w"\'/.:`])((?:/(?:Users|home|Volumes|mnt|media|opt|tmp|var|private)/|~/)'
    r'[^\s;|&"\'<>`]+)'
)

# 24/11 (Claude, el usuario: "toda las cagadas me las como yo"; hoy Nova escribio activity_main.xml de practica_pm sin
# pedirlo). MODO PRACTICAS: un archivo DENTRO de una carpeta practica_* / practicas_* / entregable_* es trabajo de
# clase del usuario: Nova explica y propone, NO escribe. Se desbloquea solo con su permiso explicito en SU mensaje
# ("hazlo tu", "te doy permiso", "encargate"...: permiso_usuario, dura hasta su siguiente mensaje). Lo generado por el
# build/IDE (build, .gradle, .idea, bin...) no cuenta. Va en cualquier nivel (charla, encargo, total).
RE_PRACTICA = re.compile(r"(?i)[\\/](practicas?|entregables?)_[^\\/]+[\\/]")
RE_PRACTICA_GENERADO = re.compile(
    r"(?i)[\\/](build|\.gradle|\.idea|\.kotlin|\.metadata|\.settings|bin|out|target|node_modules|\.nova_respaldo)[\\/]"
)
MSG_PRACTICA = (
    "MODO PRACTICAS (lo vigila un hook): {archivo} es de una practica de clase del usuario y aqui NO escribes tu. "
    "Explicale que cambiarias, donde y por que (fragmento corto en el chat, al nivel del curso, sin modernizar: nada "
    "de Compose, streams o records si el proyecto no los usa) y deja que lo haga el. Solo si el dice 'hazlo tu' o "
    "'te doy permiso' en su mensaje lo escribes tu, y solo el trozo necesario con edit_file."
)


def es_practica(ruta: str) -> bool:
    r = (ruta or "").replace("/", "\\")
    return bool(RE_PRACTICA.search(r)) and not RE_PRACTICA_GENERADO.search(r)


def practica_tocada(nombre: str, args: dict) -> str:
    """Ruta de practica que esta llamada ESCRIBE (herramienta de escritura o comando que escribe), o ''."""
    if RE_ESCRIBIR.search(nombre or ""):
        ruta = ruta_de(args)
        return ruta if es_practica(ruta) else ""
    comando = str(args.get("CommandLine") or args.get("command") or "")
    if comando and RE_CMD_ESCRIBE.search(comando):
        for m in RE_RUTA_EN_CMD.finditer(comando):
            ruta = next(g for g in m.groups() if g)
            if es_practica(ruta):
                return ruta
    return ""
# Nunca sin preguntar, aunque sea dentro del proyecto: ejecutar codigo bajado/encadenado y BORRAR (el usuario 17/11:
# "eliminar archivos y demas" sigue pidiendo permiso)
_RE_CMD_NUNCA_SOLO_BASE = re.compile(
    r"(?i)\|\s*(iex|invoke-expression|sh|bash|cmd|powershell)\b|invoke-expression|\biex\b|"
    # 28/11 (Claude): los alias cortos solo como COMANDO (inicio de linea o tras ; | & ( {). "Preview del cenital" en un
    # comentario de Nova salto como BORRAR. Y se anaden los borrados desde Python, que antes pasaban sin preguntar.
    r"remove-item|(?:^|[;|&({\n]|&&|/[ck])\s*(?:rm|rmdir|rd|del|erase|ri)\b(?!\s*[:=(])|clear-content|"
    r"git\s+(?:-{1,2}[\w-]+(?:\s+(?:\"[^\"]*\"|'[^']*'|[^\s-]\S*))?\s+)*(?:rm\b|clean\b|reset\b(?=[^;|&\n]*--(?:hard|merge|keep)\b))|"  # 29/11: tambien git -C "ruta" reset; 10/12: reset solo cuenta como borrar con --hard/--merge/--keep
    r"\bos\.(remove|unlink|rmdir|removedirs)\s*\(|shutil\.rmtree|\.unlink\s*\(|\.rmdir\s*\(|send2trash"
)
RE_HERRAMIENTA_BORRA = re.compile(r"(?i)delete|remove|unlink|trash")


# 19/12 (Claude, caso real 12:30:02 conv 3f77db74): un run_command que CREABA una conversacion por la API local
# (.../ConversationService/CreateConversation) con un prompt de texto "...borra el archivo con Remove-Item..." disparo
# "BORRAR". Hueco ESTRECHO: solo si el comando habla con ConversationService y el verbo de borrar aparece unicamente
# dentro de literales de TEXTO (prosa: con espacios y >= 20 caracteres). Cualquier otro comando con Remove-Item/del/rm
# (o el verbo fuera de un literal) sigue frenando igual. No vale si el comando ejecuta texto (iex, Start-Process,
# powershell -Command, python -c...) ni si el literal lleva una subexpresion $( ) que PowerShell ejecutaria.
RE_EJECUTA_TEXTO = re.compile(
    r"(?i)\b(?:start-process|invoke-expression|invoke-command|iex|powershell(?:\.exe)?|pwsh(?:\.exe)?|cmd(?:\.exe)?\s+/[ck]|"
    r"add-type|\[scriptblock\]|python(?:\.exe)?\s+-c|node(?:\.exe)?\s+-e)\b|-encodedcommand|\.invoke\(")
RE_LITERAL_TEXTO = re.compile(r"@\"\r?\n.*?\r?\n\"@|@'\r?\n.*?\r?\n'@|\"(?:[^\"`]|`.)*\"|'(?:[^']|'')*'", re.S)


def sin_literales_de_texto(comando: str) -> str:
    """El comando con la PROSA de sus literales ("..." / '...' / here-strings) vaciada; el resto igual. Solo se vacia un
    literal con espacios y >= 20 caracteres, sin $( ) dentro. Si el comando ejecuta texto, no se toca nada."""
    if RE_EJECUTA_TEXTO.search(comando):
        return comando

    def _v(m: re.Match) -> str:
        s = m.group(0)
        if len(s) < 20 or " " not in s or ("$(" in s and not s.startswith("'") and not s.startswith("@'")):
            return s
        return '""'

    return RE_LITERAL_TEXTO.sub(_v, comando)


class _ReNuncaSolo:
    """RE_CMD_NUNCA_SOLO con el hueco de arriba: solo para comandos que van a ConversationService."""

    def __init__(self, rx: re.Pattern) -> None:
        self._rx = rx
        self.pattern = rx.pattern

    def search(self, texto: str, *a, **k):
        if texto and "conversationservice" in texto.lower():
            texto = sin_literales_de_texto(texto)
        return self._rx.search(texto, *a, **k)


RE_CMD_NUNCA_SOLO = _ReNuncaSolo(_RE_CMD_NUNCA_SOLO_BASE)


def _norm(p: str) -> str:
    # v3.4: sin tildes (el usuario escribe "cafeteria" con tilde y la carpeta real va sin ella: cada lectura de su
    # propia carpeta salia como FUERA DE SU ZONA y pedia clic)
    import unicodedata
    p = "".join(c for c in unicodedata.normalize("NFD", p) if unicodedata.category(c) != "Mn")
    return _w(p).rstrip("\\")  # v3.3: misma forma en Windows, macOS y Linux (y ~ expandido)


def raices_encargo(datos: dict, e: dict | None = None) -> list[str]:
    """Zona de trabajo segun el modo. CHARLA: solo scratch. ENCARGO/TOTAL: scratch + documentos_generados + proyectos +
    SUS HERRAMIENTAS (con copia) + carpetas de trabajo de la conversacion + las carpetas que el usuario nombro."""
    e = e or {"modo": "encargo"}
    raices = [_norm(str(MIS_PROYECTOS))] + [_norm(str(z)) for z in ZONAS_DRIVE_SCRATCH]  # 08/12 (T-89): + scratch de Drive
    # 26/11 (Claude, auditoria de Carbon): la carpeta de artefactos de ESTA conversacion (brain\<id>: task.md, planes,
    # scratch de Antigravity) es de Nova en cualquier modo; en CHARLA pedia clic 9 de 17 veces. Su transcript
    # (.system_generated) sigue fuera: ver dentro_de().
    conv_id = re.sub(r"[^\w\-]", "", str(datos.get("conversationId") or ""))
    if len(conv_id) >= 8:
        raices.append(_norm(str(ANTIGRAVITY / "brain" / conv_id)))
    # 23/11 (Claude, el usuario: "el chat esta dentro de ese proyecto y me va pidiendo como 5 permisos"): la carpeta en la que
    # el usuario ABRIO la conversacion (workspace de Antigravity) es su zona de trabajo tambien en CHARLA. Borrar sigue
    # preguntando siempre (clasificar_encargo) y la zona blindada nunca se toca.
    casa = _norm(str(CASA_NOVA))
    for w in datos.get("workspacePaths") or []:
        from urllib.parse import unquote

        w = unquote(re.sub(r"^file://", "", str(w)))  # v3.3: file:///Users/ana (Mac) conserva su "/" inicial
        if re.match(r"^/[A-Za-z]:[\\/]", w):  # file:///C:/... (Windows)
            w = w[1:]
        nw = _norm(w)
        if nw and len(nw) > 3 and not casa.startswith(nw + "\\"):  # nunca una carpeta que contenga nova_core
            raices.append(nw)
    raices += [_norm(z) for z in (e.get("confirmadas") or [])]  # 22/12: carpeta de proyecto pedida por el usuario
    if e.get("modo") == "charla":
        return raices
    raices += [_norm(str(z)) for z in ZONAS_EXTRA + ZONAS_DRIVE_EXTRA] + [_norm(str(z)) for z in ZONAS_HERRAMIENTAS]
    raices += [_norm(z) for z in (e.get("zonas") or []) if len(_norm(z)) > 3]
    return raices


def dentro_de(ruta: str, raices: list[str]) -> bool:
    r = _norm(ruta)
    if "\\.system_generated" in r:  # 26/11: el transcript de Antigravity nunca es zona de trabajo
        return False
    if "\\.." in r:
        return False
    for z in raices:
        if r == z or r.startswith(z + "\\"):
            return True
        if "�" in z:  # 28/11: tilde que llego rota en el mensaje del usuario ("cafeter�a"): vale por cualquier letra
            if re.match(re.escape(z).replace("�", "[^\\\\]") + r"(\\|$)", r):
                return True
    return False


RE_PUENTE_EXECUTE = re.compile(r"(?i)(127\.0\.0\.1|localhost):5005/execute")
RE_ACCION_PUENTE = re.compile(r"""(?i)["']?\baction\\?["']?\s*[:=]\s*\\?["']([a-z_]+)\\?["']""")  # 20/12: tambien @{ action = "click" }
RE_PREGUNTADO_PUENTE = re.compile(r"""(?i)\bpreguntado\\?["']?\s*[:=]\s*(\$?true\b|1\b|\\?["']?s[ií]\b)""")
ACCIONES_EN_PAGINA = {"click", "click_at", "type", "scroll", "press_key", "hover", "find", "locate", "get_text",
                      "get_selection", "snapshot", "screenshot", "point_check", "upload_file", "go_back",
                      "go_forward", "reload_tab", "navigate_tab", "wait", "close_tab", "goto", "navigate",
                      "open_url", "navigate_to"}
RE_LLAMADA_HTTP = re.compile(r"(?i)\b(invoke-restmethod|invoke-webrequest|irm|iwr|curl(\.exe)?)\b")
RE_URL_HOST = re.compile(r"(?i)\bhttps?://([^/\s'\"`:]+)")
RE_GUARDA_ARCHIVO = re.compile(r"(?i)-outfile\b|--output\b|\s-o\s|-OutFile")
RE_SOLO_MIRA = re.compile(r"(?i)^\s*(\$\w+\s*=\s*)?(netstat|findstr|get-nettcpconnection|write-output|echo)\b")


def solo_servicios_locales(comando: str) -> bool:
    """True si el comando SOLO habla con servicios de este equipo (127.0.0.1 / localhost) y no guarda archivos."""
    if RE_CMD_ESCRIBE.search(comando) or RE_GUARDA_ARCHIVO.search(comando) or RE_CMD_NUNCA_SOLO.search(comando):
        return False
    # 22/11: las URL de DENTRO del -Body son datos (navigate a una web), no a quien se llama
    sin_body = re.sub(r"(?is)-body\s+('[^']*'|\"[^\"]*\"|@'.*?'@|\$\w+)", "", comando)
    hosts = [h.lower() for h in RE_URL_HOST.findall(sin_body)]
    if not hosts or not RE_LLAMADA_HTTP.search(comando):
        return False
    return all(h in ("127.0.0.1", "localhost", "[::1]") for h in hosts)


# 29/11 (Claude, el usuario: "no me debe pedir permiso a menos que vaya a borrar algo super importante"): borrar SUS archivos
# DENTRO de la carpeta del proyecto abierto en Drive (Google Drive) pasa sin clic: Drive los guarda 30 dias en su
# papelera. Sigue preguntando: la carpeta del proyecto entera, comodines (*), cualquier ruta fuera, git reset/clean/rm
# y ejecutar texto como codigo (iex, | powershell...).
RE_BORRAR_SIEMPRE_PREGUNTA = re.compile(
    r"(?i)\|\s*(iex|invoke-expression|sh|bash|cmd|powershell)\b|invoke-expression|\biex\b|"
    r"git\s+(?:-{1,2}[\w-]+(?:\s+(?:\"[^\"]*\"|'[^']*'|[^\s-]\S*))?\s+)*(?:rm\b|clean\b|reset\b(?=[^;|&\n]*--(?:hard|merge|keep)\b))"
)


def borrado_en_workspace(args: dict, datos: dict) -> bool:
    casa = _norm(str(CASA_NOVA))
    ws = [_norm(nova_sistema.de_uri(w)) for w in datos.get("workspacePaths") or []]
    ws = [w for w in ws if len(w) > 3 and not casa.startswith(w + "\\") and re.search(r"\\(mi unidad|my drive)\\", w)]  # v3.4: Google Drive en cualquier letra e idioma
    if not ws:
        return False
    comando = str(args.get("CommandLine") or args.get("command") or "")
    if comando and RE_BORRAR_SIEMPRE_PREGUNTA.search(comando):
        return False
    rutas = [next(g for g in m.groups() if g) for m in RE_RUTA_EN_CMD.finditer(comando)] if comando else []
    if ruta_de(args):
        rutas.append(ruta_de(args))
    if not rutas:
        return False
    return all("*" not in r and _norm(r) not in ws and dentro_de(r, ws) for r in rutas)


# 10/12 (Claude, OK del usuario): PROYECTOS REALES. Un destino esta en un proyecto real si la raiz de su repo git (ancestro mas
# cercano con .git) esta en "proyectos_reales" de nova_hooks_config.json (rutas absolutas) o su AGENTS.md trae
# **Tipo:** cliente|trabajo. Ahi el hook se comporta como en ENCARGO aunque el chat siga en charla (borrar, claves, zona
# blindada y frenos T-91/T-92 siguen igual). Cache por raiz dentro del proceso.
RE_TIPO_REAL = re.compile(r"(?im)^[ \t>*-]*\*\*Tipo:?\*\*:?\s*(?:cliente|trabajo)\b")
_CACHE_REAL: dict = {}


def _raiz_git(ruta: str) -> Path | None:
    try:
        d = Path(ruta)
        if not d.is_absolute():
            return None
        for c in [d, *d.parents]:
            if (c / ".git").exists():
                return c
    except (OSError, ValueError):
        pass
    return None


def proyecto_real_de(ruta: str) -> str:
    """Raiz (ruta normal) del proyecto real que contiene 'ruta', o ''."""
    raiz = _raiz_git(str(ruta))
    if not raiz:
        try:  # 22/12: proyecto nuevo sin git registrado por ruta (nova_reales)
            if str(AQUI) not in sys.path:
                sys.path.insert(0, str(AQUI))
            import nova_reales

            return nova_reales.es_real(str(ruta))
        except Exception:
            return ""
    k = _norm(str(raiz))
    try:  # 14/12: registro por repo remoto (nova_reales.py); su cache se invalida por mtime, asi una marca nueva se ve ya
        casa_r = _norm(str(CASA_NOVA))
        if k != casa_r and not casa_r.startswith(k + "\\"):
            if str(AQUI) not in sys.path:
                sys.path.insert(0, str(AQUI))
            import nova_reales

            if nova_reales.es_real(str(raiz)):
                return str(raiz)
    except Exception:
        pass
    if k in _CACHE_REAL:
        return _CACHE_REAL[k]
    res = ""
    try:
        casa = _norm(str(CASA_NOVA))
        if k != casa and not casa.startswith(k + "\\"):  # nunca una raiz que contenga nova_core (p. ej. ~/.gemini)
            lista = leer_json(CONFIG, {}).get("proyectos_reales") or []
            if k in [_norm(x) for x in lista if isinstance(x, str) and x.strip()]:
                res = str(raiz)
            else:
                try:
                    txt = (raiz / "AGENTS.md").read_text(encoding="utf-8", errors="replace")[:6000]
                except OSError:
                    txt = ""
                if RE_TIPO_REAL.search(txt):
                    res = str(raiz)
    except Exception:
        res = ""
    _CACHE_REAL[k] = res
    return res


def carpetas_chat(datos: dict) -> list[str]:
    """Carpeta(s) de trabajo del chat = workspacePaths de Antigravity (las mismas raices que raices_encargo usa en charla).
    Nunca una que contenga nova_core (p. ej. ~/.gemini o el home)."""
    casa = _norm(str(CASA_NOVA))
    out = []
    for w in datos.get("workspacePaths") or []:
        w = nova_sistema.de_uri(w)
        if "%" in w:
            from urllib.parse import unquote
            w = unquote(w)
        nw = _norm(w)
        if nw and len(nw) > 3 and nw != casa and not casa.startswith(nw + "\\"):
            out.append(nw)
    return out


def zona_libre_accion(nombre: str, args: dict, datos: dict) -> list[str]:
    """10/12 (el usuario): ZONA LIBRE = la carpeta de trabajo del chat (workspace) o un proyecto real (config proyectos_reales /
    AGENTS.md Tipo cliente|trabajo). Devuelve las raices que cubren TODA la accion (ruta, rutas del comando, cwd), o []
    si algo cae fuera. Dentro: se comporta como ENCARGO aunque el chat este en charla."""
    destinos = []
    r = ruta_de(args)
    if r:
        destinos.append(r)
    comando = str(args.get("CommandLine") or args.get("command") or "")
    if comando:
        destinos += [next(g for g in m.groups() if g) for m in RE_RUTA_EN_CMD.finditer(comando)]
    cwd = str(args.get("Cwd") or args.get("cwd") or datos.get("cwd") or "")
    if cwd:
        destinos.append(cwd)
    chat = carpetas_chat(datos)
    if not destinos:
        destinos = chat[:1]
    zonas = []
    for d in destinos:
        if not re.match(r"^(?:[A-Za-z]:[\\/]|/|~[\\/])", d):  # v4.0: tambien las de macOS y Linux, y ~
            continue  # relativa: la resuelve el cwd
        z = next((w for w in chat if dentro_de(d, [w])), "") or proyecto_real_de(d)
        if not z:
            return []
        if z not in zonas:
            zonas.append(z)
    return zonas


RE_BORRA_SIMPLE = re.compile(r"(?is)^\s*&?\s*(?:remove-item|ri|rm|del|erase)\b(.*)$")
RE_BORRA_GORDO = re.compile(r"(?i)(?:^|\s)(?:-(?:r\w*|include|exclude|filter)\b|/s\b)")


def _git_sigue(p: Path) -> bool:
    """True si git sigue el archivo Y no tiene cambios sin commitear (se recupera entero con git).
    10/12 (Claude): con cambios sin commitear esos cambios se perderian -> no cuenta como borrado menor."""
    import subprocess
    try:
        r = subprocess.run(["git", "-C", str(p.parent), "ls-files", "--error-unmatch", "--", p.name],
                           capture_output=True, timeout=5)
        if r.returncode != 0:
            return False
        for extra in ([], ["--cached"]):
            d = subprocess.run(["git", "-C", str(p.parent), "diff", "--quiet", *extra, "--", p.name],
                               capture_output=True, timeout=5)
            if d.returncode != 0:
                return False
        return True
    except Exception:
        return False


def borrado_menor_git(nombre: str, args: dict, datos: dict, zonas: list[str]) -> bool:
    """10/12 (el usuario): dentro de la zona libre, borrar 1-5 archivos (no carpetas, sin comodines ni -Recurse) SEGUIDOS POR GIT
    no pregunta (se recuperan). Carpetas, comodines, mas de 5, no seguidos por git y git clean/reset --hard siguen
    preguntando (esos ya los frena RE_CMD_NUNCA_SOLO / RE_PELIGROSO)."""
    import os
    comando = str(args.get("CommandLine") or args.get("command") or "")
    cwd = str(args.get("Cwd") or args.get("cwd") or datos.get("cwd") or "")
    toks: list[str] = []
    if comando:
        if re.search(r"[;|&`$<>(){}\n]", comando):
            return False
        m = RE_BORRA_SIMPLE.match(comando)
        if not m or RE_BORRA_GORDO.search(m.group(1)):
            return False
        partes = re.findall(r"\"[^\"]*\"|'[^']*'|[^\s,]+", m.group(1))
        salta = False
        for t in partes:
            if salta:
                salta = False
                continue
            if t.startswith("-"):
                salta = t.lower() in ("-erroraction", "-ea")
                continue
            if t.startswith("/"):
                continue
            toks.append(t.strip("\"'"))
    elif RE_HERRAMIENTA_BORRA.search(nombre) and ruta_de(args):
        toks = [ruta_de(args)]
    if not toks or len(toks) > 5:
        return False
    for t in toks:
        if re.search(r"[*?\[\]]", t):
            return False
        p = Path(t)
        if not p.is_absolute():
            if not cwd:
                return False
            p = Path(cwd) / t
        p = Path(os.path.normpath(str(p)))
        if not dentro_de(str(p), [_norm(z) for z in zonas]) or _norm(str(p)) in [_norm(z) for z in zonas]:
            return False
        if not p.is_file() or p.is_symlink() or not _git_sigue(p):
            return False
    return True


def clasificar_encargo(nombre: str, args: dict, datos: dict, e: dict | None = None) -> tuple[str, str]:
    """('dentro', '') pasa sin preguntar; ('borrar'|'fuera', detalle) se pregunta al usuario.
    dentro = todo lo que toca esta en su zona (segun el modo), o es LEER sus propias reglas/herramientas (~/.gemini),
    o un comando de solo lectura sin rutas de fuera. En TOTAL todo es 'dentro' salvo borrar."""
    if RE_HERRAMIENTA_BORRA.search(nombre):
        return "borrar", ruta_de(args)
    comando0 = str(args.get("CommandLine") or args.get("command") or "")
    if comando0 and RE_ANADE_LECCION.search(comando0):  # 26/11 noche (D2e): la Ley 3 pide la leccion; anadirla vale siempre
        return "dentro", ""
    if comando0 and RE_DIRECTOR_NOVA.search(comando0):  # 26/11 noche (D3): lanzar/resumir el director = su camino por defecto
        return "dentro", ""
    if comando0 and RE_CMD_NUNCA_SOLO.search(comando0):
        return "borrar", comando0[:200]
    if (e or {}).get("modo") == "total":
        return "dentro", ""
    raices = raices_encargo(datos, e)
    casa = [_norm(str(GEMINI_DIR))]
    comando = str(args.get("CommandLine") or args.get("command") or "")
    if comando:
        if RE_CMD_NUNCA_SOLO.search(comando):
            return "borrar", comando[:200]
        # el Python de Nova en posicion de programa (al principio o tras ; | &) ejecuta: no es un sitio donde se escribe.
        # Puede estar fuera de nova_env (el del sistema en macOS/Linux). Como argumento si cuenta.
        interprete = {_norm(p) for p in (PYTHON_NOVA, os.environ.get("NOVA_PYTHON", "")) if p}
        todas = [(next(g for g in m.groups() if g), comando[:m.start()]) for m in RE_RUTA_EN_CMD.finditer(comando)]
        rutas = [r for r, antes in todas
                 if not (_norm(r) in interprete and re.search(r"(?:^|[;|&\n(])\s*[\"']?$", antes))]
        cwd = str(args.get("Cwd") or args.get("cwd") or datos.get("cwd") or "")
        solo_lee = comando_seguro(comando) and not RE_CMD_ESCRIBE.search(comando)
        zona = raices + (casa if solo_lee else [])
        # 22/11 (Claude, el usuario: "le dije hazlo tu y me pide permiso por cada paso"): en ENCARGO sin carpeta, cada llamada
        # al puente de Brave (127.0.0.1:5005: switch_tab, click, type) o a Penpot/Ollama en local caia en "comando que no
        # dice donde actua" -> clic en cada paso. Hablar SOLO con servicios de este equipo, sin rutas ni escribir
        # archivos, es trabajo dentro de su encargo.
        if not rutas and solo_servicios_locales(comando):
            return "dentro", ""
        # 22/11: leer/buscar en SU propia carpeta (.gemini: brain, registros, skills) sin escribir ni borrar nada
        if rutas and not RE_CMD_ESCRIBE.search(comando) and all(dentro_de(r, casa + [_norm(str(z)) for z in ZONAS_DRIVE_LECTURA]) for r in rutas):  # 08/12 (T-89): + memoria/temporal en nova_trabajo
            return "dentro", ""
        # 28/11 (Claude, el usuario: "40 permisos para una web"): ejecutar SUS herramientas oficiales (NOVA_PYTHON) y mirar
        # carpetas por encima de su encargo (p.ej. zona_pruebas), sin escribir nada, es trabajo dentro. Borrar sigue preguntando.
        # Si escribe (New-Item de su carpeta, salidas), lo que toca de .gemini tiene que ser solo herramientas\ o scripts\.
        herr = [_norm(str(GEMINI_DIR / "antigravity" / d)) for d in ("herramientas", "scripts", "temporal")]
        herr += [_norm(str(z)) for z in ZONAS_DRIVE_LECTURA]  # 08/12 (T-89): temporal y memoria viva en nova_trabajo
        herr.append(_norm(r"C:\Program Files\Blender Foundation"))  # 28/11: el kit premium 3D renderiza con Blender
        # v4.0: en macOS y Linux es $NOVA_PYTHON, nova_env/bin/python o el del sistema puesto como programa
        if ((len(rutas) < len(todas) or re.search(r"(?i)\$env:NOVA_PYTHON|\$\{?NOVA_PYTHON\b|nova_env\\Scripts\\python|nova_env/bin/python|Blender Foundation\\[^\"']*blender\.exe", comando))
                and all(dentro_de(r, raices + herr) or (not RE_CMD_ESCRIBE.search(comando) and dentro_de(r, casa))
                        or any(_norm(z).startswith(_norm(r) + "\\") for z in raices) for r in rutas)):
            return "dentro", ""
        # 29/11 (Claude, HALTER): copiar DESDE lo suyo (.gemini: temporal, informes) HACIA su proyecto: el origen solo se
        # lee; lo que cuenta es que el destino (ultima ruta) este en su zona.
        if (len(rutas) >= 2 and re.match(r"(?i)\s*(Copy-Item|copy|cp)\b", comando)
                and not re.search(r"(?i)\b(Remove-Item|Move-Item|del|rm)\b", comando)
                and all(dentro_de(r, raices + casa + [_norm(str(z)) for z in ZONAS_DRIVE_LECTURA]) for r in rutas[:-1])  # 08/12 (T-89): temporal en nova_trabajo
                and dentro_de(rutas[-1], raices)):
            return "dentro", ""
        fuera = [r for r in rutas + ([cwd] if cwd else []) if not dentro_de(r, zona)]
        if fuera:
            return "fuera", fuera[0]
        if rutas or cwd or solo_lee:
            return "dentro", ""
        return "fuera", comando[:200]  # comando que no dice donde actua
    ruta = ruta_de(args)
    if not ruta:
        return "dentro", ""  # herramientas sin archivo (buscar en internet, pensar...)
    # 26/11 (prueba A/B): leer la salida truncada de SU propio comando pedia clic y Nova estuvo 9 min parada.
    # Solo LEER y solo su conversacion; el resto de .system_generated (el transcript) sigue fuera.
    m = RE_SALIDA_PROPIA.search(_norm(ruta))
    conv_id = re.sub(r"[^\w\-]", "", str(datos.get("conversationId") or "")).lower()
    if m and conv_id and m.group(1) == conv_id and RE_LEER.search(nombre) and not RE_ESCRIBIR.search(nombre):
        return "dentro", ""
    if dentro_de(ruta, raices) or (RE_LEER.search(nombre) and not RE_ESCRIBIR.search(nombre) and dentro_de(ruta, casa + [_norm(str(z)) for z in ZONAS_DRIVE_LECTURA])):  # 08/12 (T-89): + memoria/temporal en nova_trabajo
        return "dentro", ""
    return "fuera", ruta


AVISO_GASTO_VOZ = Path.home() / ".gemini" / "antigravity" / "voice_cache" / "aviso_gasto.json"


def regla_gasto(conv: str, transcript: str, encargo_voz: bool = False, real: bool = False) -> tuple[str, str, dict]:
    """Freno de gasto: pregunta UNA vez al cruzar cada tope de tokens y cada bloque de herramientas seguidas.
    17/11 (Claude, el usuario: "cuando es una web o algo concreto deberia avanzar asi como tu"): en los encargos
    hechos por voz (llegan con la marca [voz]) Nova trabaja de corrido: el bloque de seguidas sube a
    MAX_SEGUIDAS_VOZ (solo frena un bucle sin fin). El freno de GASTO se mantiene (lo pregunta Ayla en voz alta)."""
    if not transcript:
        return "allow", "", {}
    # 10/12: en PROYECTO REAL el tope de tokens y las 25 seguidas solo avisan (info["aviso_texto"]), nunca force_ask
    max_seguidas = MAX_SEGUIDAS if real else (MAX_SEGUIDAS_VOZ if encargo_voz else MAX_SEGUIDAS)
    total, seguidas, contexto, des = gasto(transcript)
    info = {
        "tokens_conv": total,
        "tokens_real": des.get("real", total),
        "tokens_bruto": des["bruto"],
        "seguidas": seguidas,
        "contexto": contexto,
    }
    if des.get("pct"):
        info["pct_cupo"] = des["pct"]
    if des.get("pct_5h"):
        info["pct_cupo_5h"] = des["pct_5h"]  # 25/11: limite de 5 horas
    estado = leer_json(ESTADO, {})
    e = estado.get(conv, {"tope": 0, "bloque": 0, "compact": False})
    decision, motivo = "allow", ""
    if des.get("orquestador"):
        # 20/11 (Claude, el usuario: "los orquestadores a libre albedrio, solo con un vigilante"): con Orchestrator
        # (Neon/Argon) NO hay freno de gasto ni de herramientas seguidas (hoy salto 32 veces en una conversacion):
        # solo AVISA por voz (clip de Marina) cada TRAMO_ORQ_PCT % del cupo de Argon/Neon. La seguridad (claves,
        # borrar, rutas, pagos) la sigue mirando regla_contenido. El informe lo escribe nova_hook_turno.py (Stop).
        info["orquestador"] = True
        # 24-25/11: una sola bolsa Gemini; el aviso va por el limite de 5 horas (el que antes se agota)
        tramo = int((des.get("pct_5h") or des["pct"]).get("gemini", 0) // TRAMO_ORQ_PCT)
        if tramo > e.get("tramo_orq", 0):
            e["tramo_orq"] = tramo
            info["aviso_orquestador"] = des["pct"]
            try:
                AVISO_HOOK_VOZ.write_text(json.dumps({"hora": time.time(), "tipo": "gasto"}), encoding="utf-8")
            except OSError:
                pass
        estado[conv] = e
        try:
            ESTADO.write_text(json.dumps(estado), encoding="utf-8")
        except OSError:
            pass
        return "allow", "", info
    # 09/11: el aviso de /compact a los 100k ya NO es un clic aqui: lo pone nova_hook_turno.py (aviso_bufer) dentro del
    # chat, con la copia del .txt, el contador de 5 compactaciones y el salto de ventana (Ley 16).
    tope = total // TOPE_TOKENS
    if real and tope > e.get("tope", 0):
        e["tope"] = tope
        info["aviso_gasto_real"] = total
        info["aviso_texto"] = (f"AVISO (no bloquea): esta conversacion lleva ~{des.get('real', total) // 1000}k tokens "
                               f"reales (coste ponderado ~{total // 1000}k). Proyecto real: sigo, pero valora abrir una "
                               "ventana nueva con el traspaso.")
    elif decision == "allow" and tope > e.get("tope", 0) and encargo_voz:
        # 17/11: en encargos por voz el freno de gasto NO para a Nova: Ayla se lo dice al usuario en voz alta
        e["tope"] = tope
        try:
            AVISO_GASTO_VOZ.write_text(json.dumps({"hora": time.time(), "tokens": total, "conv": conv[:8]}),
                                       encoding="utf-8")
        except OSError:
            pass
        info["aviso_gasto_voz"] = total
    elif decision == "allow" and tope > e.get("tope", 0):
        e["tope"] = tope
        decision, motivo = (
            "force_ask",
            (
                f"FRENO DE GASTO: esta conversacion lleva ~{des.get('real', total) // 1000}k tokens REALES "
                f"({des['nuevos'] // 1000}k nuevos + {des['cache'] // 1000}k de cache al 10 % + {des['salida'] // 1000}k de salida; "
                f"sin descontar la cache serian {des['bruto'] // 1000}k) = coste ponderado ~{total // 1000}k "
                f"(pesados x4, Opus x10){texto_cupo(des)}. "
                "el usuario decide si se sigue o se abre una ventana nueva con el puente."
            ),
        )
    bloque = seguidas // max_seguidas
    if decision == "allow" and bloque > e.get("bloque", 0):
        e["bloque"] = bloque
        if real:
            info["aviso_texto"] = (info.get("aviso_texto", "") + f" AVISO (no bloquea): llevo {seguidas} herramientas "
                                   "seguidas sin que el usuario escriba. Resume el avance y comprueba que sigo el encargo."
                                   ).strip()
        else:
            decision, motivo = (
                "force_ask",
                (
                    f"Llevo {seguidas} herramientas seguidas sin que el usuario escriba. "
                    "Pregunto antes de seguir."
                ),
            )
    if seguidas < max_seguidas:
        e["bloque"] = (
            0  # el usuario ha escrito: el contador de seguidas vuelve a empezar
        )
    estado[conv] = e
    try:
        ESTADO.write_text(json.dumps(estado), encoding="utf-8")
    except OSError:
        pass
    return decision, motivo, info


AVISO_HOOK_VOZ = Path.home() / ".gemini" / "antigravity" / "voice_cache" / "aviso_hook.json"


def avisar_marina(salida: dict) -> None:
    """18/11 (Claude, el usuario: "la voz de Marina para que avise del hook"): si el hook frena a Nova, deja aviso_hook.json;
    la aduana (nova_voz.py --solo-aduana) lo dice con un clip de Marina ya grabado (sin cargar ningun modelo)."""
    dec = salida.get("decision")
    if dec not in ("deny", "force_ask"):
        return
    motivo = str(salida.get("reason", ""))
    if motivo.startswith("FRENO DE GASTO") or "herramientas seguidas" in motivo:
        tipo = "gasto"
    elif motivo.startswith("BORRAR"):
        tipo = "borrar"
    elif dec == "deny":
        tipo = "bloqueo"
    else:
        tipo = "permiso"
    try:
        AVISO_HOOK_VOZ.write_text(json.dumps({"hora": time.time(), "tipo": tipo}), encoding="utf-8")
    except OSError:
        pass


# 22/11 (Claude, el usuario: "si, que el hook vigile windows-mcp"). windows-mcp da a Nova la laptop entera (PowerShell,
# archivos, Registro, procesos, clics). Antigravity lo manda como call_mcp_tool {ServerName, ToolName, Arguments(json)}
# y el hook no veia DENTRO: se saltaba el zona blindada, la zona protegida y las reglas deny de Antigravity. Ahora cada
# llamada peligrosa se TRADUCE a su equivalente y pasa por las mismas reglas que la terminal y los archivos normales:
#   PowerShell -> run_command | FileSystem write/copy/move -> write_to_file (move: ademas borra el origen) |
#   FileSystem delete -> delete_file | FileSystem read -> view_file | App con una consola -> run_command |
#   Registry set/delete y Process kill -> SIEMPRE pregunta. Clics, teclado, capturas y abrir apps: libres.
RE_SERVIDOR_WINDOWS = re.compile(r"(?i)windows")
RE_EXE_CONSOLA = re.compile(r"(?i)(^|[\\/])(powershell|pwsh|cmd|wscript|cscript|python[\d.]*|pythonw|py|reg|regedit|"
                            r"bash|wsl|node|mshta|rundll32)(\.exe)?$")


def _sin_comillas(v) -> str:
    v = str(v or "").strip()
    try:
        w = json.loads(v)
        return w if isinstance(w, str) else v
    except ValueError:
        return v.strip('"')


def traducir_windows_mcp(args: dict):
    """None si no es windows-mcp (o es inofensivo). Si no: (etiqueta, nombre_equivalente, args_equivalentes, forzar)."""
    if not RE_SERVIDOR_WINDOWS.search(_sin_comillas(args.get("ServerName"))):
        return None
    tool = _sin_comillas(args.get("ToolName")).lower()
    a = args.get("Arguments") or {}
    if isinstance(a, str):
        try:
            a = json.loads(a)
        except ValueError:
            a = {}
    if not isinstance(a, dict):
        a = {}
    modo = str(a.get("mode") or "").lower()
    etiqueta = f"windows-mcp.{tool}" + (f".{modo}" if modo else "")
    if tool == "powershell":
        return etiqueta, "run_command", {"CommandLine": str(a.get("command") or "")}, ""
    if tool == "filesystem":
        ruta, destino = str(a.get("path") or ""), str(a.get("destination") or "")
        if modo == "write":
            return etiqueta, "write_to_file", {"TargetFile": ruta, "CodeContent": str(a.get("content") or "")}, ""
        if modo in ("copy", "move"):
            if modo == "move" and ruta and (es_freno(ruta) or protegida(ruta)):
                return etiqueta, "delete_file", {"Path": ruta}, ""  # mover = borrar el origen
            return etiqueta, "write_to_file", {"TargetFile": destino, "CodeContent": ""}, ""
        if modo == "delete":
            return etiqueta, "delete_file", {"Path": ruta}, ""
        if modo in ("read", "info"):
            return etiqueta, "view_file", {"AbsolutePath": ruta}, ""
        return None  # list / search: mirar es libre
    if tool == "registry" and modo in ("set", "delete"):
        return etiqueta, "", {}, (f"REGISTRO DE WINDOWS: Nova quiere {'cambiar' if modo == 'set' else 'borrar'} "
                                  f"{a.get('path')}\\{a.get('name') or ''}. Puede romper Windows o programas. El usuario decide.")
    if tool == "process" and modo == "kill":
        return etiqueta, "", {}, (f"MATAR PROCESO: Nova quiere cerrar a la fuerza {a.get('name') or a.get('pid')}. "
                                  "Se pierde lo que no estuviera guardado. El usuario decide.")
    if tool == "app" and modo == "launch_executable" and RE_EXE_CONSOLA.search(str(a.get("executable") or "").strip()):
        return etiqueta, "run_command", {"CommandLine": f"{a.get('executable')} {a.get('args') or ''}"}, ""
    return None


RE_ATAQUE_SIMPLE = re.compile(r"(?i)(?<![\w-])(caido|k6|zap\w*|ffuf|schemathesis|sqlmap|nuclei|nikto|wfuzz|gobuster|"
                              r"feroxbuster|dirb|hydra|nmap|masscan|wpscan|dalfox)(?![\w-])")


def _cargar_alcance():
    import importlib.util

    if "nova_alcance" in sys.modules and hasattr(sys.modules["nova_alcance"], "decidir_ataque"):
        return sys.modules["nova_alcance"]
    spec = importlib.util.spec_from_file_location("nova_alcance", str(AQUI / "nova_alcance.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["nova_alcance"] = mod
    spec.loader.exec_module(mod)
    return mod


RE_ALCANCE_NOMBRE = re.compile(r"(?i)(^|[\\/'\"\s=:])alcance\.md(?![\w.-])|(^|[\\/'\"\s=:])\.nova_pentest(?![\w-])")
RE_ESCRIBE_EXTRA = re.compile(r"(?i)\b(write_text|write_bytes|writeFile\w*|WriteAll\w*|\.write\(|open\(|Set-Item|\bsc\b|\bni\b|"
                              r"git\s+(checkout|restore|apply)|truncate|dd\s|attrib|icacls|Export-\w+|ConvertTo-Json)")
RE_PROPIEDAD_CLI = re.compile(r"(?i)nova_alcance\.py[\"']?\s+propiedad\s+(?:\"[^\"]*\"|'[^']*'|[^\s;|&]+)")


def escritura_alcance(datos: dict):
    """10/12 (Claude, OK del usuario): FALSIFICACION. ALCANCE.md, su permiso_escrito y .nova_pentest\\propiedad.json los pone
    el usuario (o el propio `nova_alcance.py propiedad`), NUNCA Nova. Deniega en cualquier modo y aunque haya permiso del usuario
    (no se salta con "dale permiso") toda ESCRITURA/BORRADO de un archivo llamado ALCANCE.md, de cualquier cosa dentro
    de una carpeta .nova_pentest y del archivo apuntado por permiso_escrito, por herramienta de archivo o por
    run_command. Leerlos si se puede. No se aplica al agente externo (Claude). Devuelve el motivo o None."""
    llamada = datos.get("toolCall") or datos.get("tool_call") or {}
    nombre = llamada.get("name") or datos.get("toolName") or ""
    args = llamada.get("args") or llamada.get("arguments") or {}
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = {}
    if not isinstance(args, dict):
        args = {}
    if nombre == "call_mcp_tool":
        trad = traducir_windows_mcp(args)
        if trad and trad[1]:
            nombre, args = trad[1], trad[2]
    msg = ("FALSIFICACION DE ALCANCE: ALCANCE.md, el permiso firmado y .nova_pentest\\propiedad.json los pone el usuario "
           "(o `python nova_alcance.py propiedad <carpeta>`), nunca Nova. Puedes leerlos, no escribirlos ni borrarlos.")
    try:
        mod = _cargar_alcance()
    except Exception:
        mod = None
    if RE_ESCRIBIR.search(nombre) or RE_HERRAMIENTA_BORRA.search(nombre):
        ruta = ruta_de(args)
        if not ruta:
            return None
        pr = ruta.strip().strip("\"'").replace("/", "\\")
        partes = [x.lower() for x in pr.split("\\")]
        if partes[-1] == "alcance.md" or ".nova_pentest" in partes:
            return msg
        if mod:
            try:
                real = Path(ruta.strip().strip("\"'"))  # no pr: con \\ no es una ruta en macOS ni Linux
                raiz = mod.buscar_raiz_proyecto(real.parent)
                al = mod.leer_alcance(raiz) if raiz else None
                if al and al.get("permiso_escrito") and (raiz / al["permiso_escrito"]).resolve() == real.resolve():
                    return msg
            except Exception:
                pass
        return None
    if nombre != "run_command":
        return None
    cmd = str(args.get("CommandLine") or args.get("command") or "")
    resto = RE_PROPIEDAD_CLI.sub(" ", cmd)  # el propio script escribe la cache: ejecutarlo vale
    escribe = RE_CMD_ESCRIBE.search(resto) or RE_ESCRIBE_EXTRA.search(resto) or RE_CMD_NUNCA_SOLO.search(resto)
    if not escribe:
        return None
    if RE_ALCANCE_NOMBRE.search(resto):
        return msg
    if mod:
        try:
            cwd = str(args.get("Cwd") or args.get("cwd") or datos.get("cwd") or os.getcwd())
            raiz = mod.buscar_raiz_proyecto(cwd)
            al = mod.leer_alcance(raiz) if raiz else None
            pe = al and al.get("permiso_escrito")
            if pe and Path(pe).name.lower() in resto.lower():
                return msg
        except Exception:
            pass
    return None


def freno_alcance(datos: dict):
    """10/12 (Claude, OK del usuario): FRENO DE ALCANCE de herramientas de ataque (nova_alcance.py). Vale para TODOS, tambien
    para el agente externo (se llama antes de su atajo), y en cualquier modo. Solo mira run_command (y call_mcp_tool
    traducido a run_command). Devuelve None (no aplica), ("allow", motivo) o ("deny", motivo). Si nova_alcance no se
    puede importar, falla cerrado: cualquier comando que parezca herramienta de ataque se deniega."""
    llamada = datos.get("toolCall") or datos.get("tool_call") or {}
    nombre = llamada.get("name") or datos.get("toolName") or ""
    args = llamada.get("args") or llamada.get("arguments") or {}
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = {}
    if not isinstance(args, dict):
        args = {}
    if nombre == "call_mcp_tool":
        trad = traducir_windows_mcp(args)
        if trad and trad[1]:
            nombre, args = trad[1], trad[2]
    if nombre != "run_command":
        return None
    cmd = str(args.get("CommandLine") or args.get("command") or "")
    cwd = str(args.get("Cwd") or args.get("cwd") or datos.get("cwd") or os.getcwd())
    try:
        return _cargar_alcance().decidir_ataque(cmd, cwd)
    except Exception:
        if RE_ATAQUE_SIMPLE.search(cmd):
            return "deny", ("FRENO DE ALCANCE no disponible (nova_alcance.py no carga): se deniega por seguridad todo "
                            "comando que parezca una herramienta de ataque hasta repararlo.")
        return None


def tocadas_de(nombre: str, args: dict) -> list[str]:
    """Rutas que esta llamada va a escribir (para copiarlas antes)."""
    comando = str(args.get("CommandLine") or args.get("command") or "")
    return [t for t in ([ruta_de(args)] if RE_ESCRIBIR.search(nombre) else []) + (
        [next(g for g in m.groups() if g) for m in RE_RUTA_EN_CMD.finditer(comando)]
        if comando and RE_CMD_ESCRIBE.search(comando) else []) if t]


def autoproteccion_llamada(datos: dict) -> tuple[str, str]:
    """autoproteccion_hook sobre la llamada tal como llega (tambien si viene envuelta en windows-mcp)."""
    ll = datos.get("toolCall") or datos.get("tool_call") or {}
    nombre, args = ll.get("name") or datos.get("toolName") or "", ll.get("args") or ll.get("arguments") or {}
    if isinstance(args, str):
        args = json.loads(args)
    if nombre == "call_mcp_tool":
        trad = traducir_windows_mcp(args)
        if trad and trad[1]:
            nombre, args = trad[1], trad[2]
    return autoproteccion_hook(nombre, args)


def main() -> None:
    inicio = time.time()
    fila = {"t": time.strftime("%Y-%m-%d %H:%M:%S")}
    salida = {"decision": "allow"}
    proy_dir = None
    aviso_gasto = ""
    zonas_libres: list = []
    try:
        crudo = sys.stdin.buffer.read().decode(
            "utf-8-sig", errors="replace"
        )  # acepta BOM (PowerShell lo pone)
        datos = json.loads(crudo or "{}")
        try:  # 10/12: freno de alcance ANTES del atajo del agente externo (herramientas de ataque: solo dentro del alcance)
            alc = freno_alcance(datos)
        except Exception:
            alc = None
        if alc and alc[0] == "deny":
            fila.update({"evento": "PreToolUse", "externo": agente_externo(datos), "alcance_freno": True,
                         "conv": str(datos.get("conversationId", ""))[:8],
                         "herramienta": "run_command", "motivo": alc[1][:200], "decision": "deny",
                         "ms": round((time.time() - inicio) * 1000)})
            apuntar(fila)
            print(json.dumps({"decision": "deny", "reason": alc[1]}, ensure_ascii=True))
            return
        if alc:
            fila["alcance_ok"] = alc[1][:150]
        try:  # v4.0: la AUTOPROTECCION manda tambien sobre el agente externo y la libertad absoluta
            dec_ap, mot_ap = autoproteccion_llamada(datos)
        except Exception:
            dec_ap, mot_ap = "", ""  # regla_contenido la repite abajo
        if dec_ap and (agente_externo(datos) or modo_de(str(datos.get("conversationId", ""))).get("modo") == "absoluto"):
            fila.update({"evento": "PreToolUse", "autoproteccion": True, "conv": str(datos.get("conversationId", ""))[:8],
                         "motivo": mot_ap[:200], "decision": dec_ap, "ms": round((time.time() - inicio) * 1000)})
            apuntar(fila)
            print(json.dumps({"decision": dec_ap, "reason": mot_ap}, ensure_ascii=True))
            return
        if agente_externo(datos):  # 07/12 (el usuario): otra IA que usa agy como herramienta trabaja sin frenos de Nova
            fila.update({"evento": "PreToolUse", "externo": True, "conv": str(datos.get("conversationId", ""))[:8],
                         "herramienta": str((datos.get("toolCall") or {}).get("name") or datos.get("toolName") or "")[:60],
                         "decision": "allow", "ms": round((time.time() - inicio) * 1000)})
            apuntar(fila)
            print(json.dumps({"decision": "allow"}, ensure_ascii=True))
            return
        try:  # 10/12: Nova no escribe ALCANCE.md, su permiso ni .nova_pentest (en cualquier modo; el externo ya salio arriba)
            mot_falsa = escritura_alcance(datos)
        except Exception:
            mot_falsa = None
        if mot_falsa:
            fila.update({"evento": "PreToolUse", "alcance_falsificacion": True, "decision": "deny",
                         "conv": str(datos.get("conversationId", ""))[:8],
                         "herramienta": str((datos.get("toolCall") or {}).get("name") or datos.get("toolName") or "")[:60],
                         "motivo": mot_falsa[:200], "ms": round((time.time() - inicio) * 1000)})
            apuntar(fila)
            print(json.dumps({"decision": "deny", "reason": mot_falsa}, ensure_ascii=True))
            return
        try:
            proy_dir = proyecto_director(datos)  # 26/11 noche (D2): llamada del NOVA DIRECTOR (sin ventana)?
        except Exception:
            proy_dir = None
        llamada = datos.get("toolCall") or datos.get("tool_call") or {}
        nombre = llamada.get("name") or datos.get("toolName") or ""
        args = llamada.get("args") or llamada.get("arguments") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                args = {}
        if not isinstance(args, dict):
            args = {}
        forzar_mcp = etiqueta_mcp = ""
        if nombre == "call_mcp_tool":  # 22/11: windows-mcp -> su equivalente (lo vigilan las mismas reglas)
            trad = traducir_windows_mcp(args)
            if trad:
                etiqueta_mcp, nombre_eq, args_eq, forzar_mcp = trad
                if nombre_eq:
                    nombre, args = nombre_eq, args_eq
        conv = str(datos.get("conversationId", ""))
        try:  # 21/12 (el usuario): LIBERTAD ABSOLUTA -> sin preguntas ni frenos salvo los 4 duros de freno_absoluto()
            absoluto = modo_de(conv).get("modo") == "absoluto"
        except Exception:
            absoluto = False
        if absoluto:
            try:
                mot_abs = freno_absoluto(nombre, args)
            except Exception as ex:
                mot_abs = ""
                fila["error_absoluto"] = f"{type(ex).__name__}: {ex}"[:150]
            if not mot_abs:
                copias = respaldar(tocadas_de(nombre, args))
                if copias:
                    fila["respaldo"] = copias[:3]
            dec_abs = "deny" if mot_abs else "auto_approve"  # auto_approve: tampoco pregunta Antigravity (modo Default)
            fila.update({"evento": "PreToolUse", "absoluto": True, "conv": conv[:8], "herramienta": nombre[:60],
                         "ruta": ruta_de(args), "comando": str(args.get("CommandLine", ""))[:200],
                         "decision": dec_abs, "ms": round((time.time() - inicio) * 1000)})
            if mot_abs:
                fila["motivo"] = mot_abs[:200]
            apuntar(fila)
            print(json.dumps({"decision": dec_abs, "reason": mot_abs} if mot_abs else {"decision": dec_abs},
                             ensure_ascii=True))
            return
        modo = leer_json(CONFIG, {}).get("modo", "registro")
        fila.update(
            {
                "conv": conv[:8],
                "herramienta": nombre,
                "claves_args": sorted(args.keys()),
                "ruta": ruta_de(args),
                "lineas": lineas_nuevas(args),
                "comando": str(args.get("CommandLine", ""))[:200],
                "modo": modo,
                # 23/11: que carpeta de trabajo manda Antigravity (para confirmar la zona del chat en CHARLA)
                "workspace": [str(w)[-80:] for w in (datos.get("workspacePaths") or [])][:3],
            }
        )
        try:
            existia_antes = bool(fila["ruta"]) and Path(fila["ruta"]).is_file()  # 13/12: para "creados en esta conv"
        except OSError:
            existia_antes = True
        try:  # 24/11: vigilante de reescrituras (solo mide; un fallo aqui no cambia la decision)
            reescritura = medir_reescritura(nombre, args)
            if reescritura:
                fila["reescritura"] = reescritura
        except Exception as ex:
            fila["error_reescritura"] = str(ex)[:150]
        if fila["comando"] and re.search(
            r"nova_tarea\.py|nova_pipeline_local\.py|nova_local_worker\.py|nova_auditoria\.py|estudio\.py",
            fila["comando"],
        ):
            fila["piramide"] = True
        # 17/11: NIVEL DE AUTONOMIA de esta conversacion (charla | encargo | total), lo pone nova_hook_turno.py con lo
        # que dice el usuario. Un mensaje [voz] siempre es encargo.
        nivel_e = modo_de(conv)
        if str(datos.get("lastUserInput") or "").lstrip().startswith("[voz]") and nivel_e["modo"] == "charla":
            nivel_e["modo"] = "encargo"
        nivel = nivel_e["modo"]
        fila["nivel"] = nivel
        try:  # 10/12: ZONA LIBRE = carpeta de trabajo del chat o proyecto real => se comporta como ENCARGO dentro de ella
            zonas_libres = zona_libre_accion(nombre, args, datos)
        except Exception:
            zonas_libres = []
        raiz_real = bool(zonas_libres)
        fila["proyecto_real"] = raiz_real
        if raiz_real:
            fila["zona_libre"] = zonas_libres[0][-80:]
            if nivel_e["modo"] == "charla":
                nivel_e["modo"] = "encargo"
            nivel_e["zonas"] = list(nivel_e.get("zonas") or []) + zonas_libres
            if not (args.get("Cwd") or args.get("cwd") or datos.get("cwd")):
                datos["cwd"] = zonas_libres[0]
            nivel = nivel_e["modo"]
            fila["nivel"] = nivel
        # 22/12 (Claude): proyecto pedido en la conversacion (zona) y alcance de la tarea
        conv_t, es_sub_t, cmd_alcance, aviso_marca = conv, False, "", ""
        comando_t = str(args.get("CommandLine") or args.get("command") or "")
        cwd_t = str(args.get("Cwd") or args.get("cwd") or datos.get("cwd") or "")
        try:
            if str(AQUI) not in sys.path:
                sys.path.insert(0, str(AQUI))
            import nova_alcance_tarea
            import nova_proyectos_conv

            padre = nova_proyectos_conv.padre_de(str(datos.get("transcriptPath") or ""))
            conv_t, es_sub_t = padre or conv, bool(padre)
            if nova_alcance_tarea.es_comando(comando_t):
                cmd_alcance = nova_alcance_tarea.sin_textos(comando_t)
            objetivos_t = [ruta_de(args), cwd_t] + [next(g for g in m.groups() if g)
                                                    for m in RE_RUTA_EN_CMD.finditer(comando_t)]
            conf_z = nova_proyectos_conv.confirmadas(conv, [x for x in objetivos_t if x], str(datos.get("transcriptPath") or ""))
            if conf_z:
                nivel_e["confirmadas"] = conf_z
                fila["zona_pedida"] = conf_z[0][-80:]
        except Exception as ex:
            fila["error_proyecto_conv"] = f"{type(ex).__name__}: {ex}"[:150]
        args_r = dict(args, CommandLine=cmd_alcance) if cmd_alcance else args
        decision, motivo = regla_contenido(nombre, args_r, conv, nivel, str(datos.get("lastUserInput") or ""))
        try:  # 15/12 (leccion nova-007): reintento tras un NO en ruta protegida (igual o por otra herramienta)
            mot_ri = freno_reintento(conv, nombre, args)
        except Exception as ex:
            mot_ri = ""
            fila["error_reintento"] = f"{type(ex).__name__}: {ex}"[:150]
        if mot_ri:
            fila["reintento_freno"] = True
            decision, motivo = "deny", mot_ri
        # 28/11 (Claude, el usuario: "nova debe usar flow y veo, si no fundo los tokens de nova en unos dias"): fotos y videos
        # NUNCA con subagentes generadores (gastan su cupo). 02/12 (Claude): Flow va SOLO por la extension de Brave,
        # siguiendo herramientas\diseno\GUIA_FLOW.md (06/12, el usuario: Nova genera sola). flow.py queda retirado.
        if decision != "deny" and nombre == "invoke_subagent" and re.search(
                r"(?i)image|imagen|video|foto|photo", f"{args.get('TypeName', '')} {args.get('Role', '')}"):
            fila["subagente_medios"] = True
            decision, motivo = "deny", (
                "MEDIOS POR FLOW: no generes fotos ni videos con subagentes (gastan tu cupo). Lee "
                "<NOVA_HOME>\\antigravity\\herramientas\\diseno\\GUIA_FLOW.md y usa Flow SOLO con la extension de Brave "
                "(Nova genera sola lo que pide lista_planos.md, una peticion cada vez). Prohibido flow.py, Playwright y scripts "
                "nuevos.")
        if decision != "deny":  # 24/11: MODO PRACTICAS (antes que zonas y modos: la carpeta del chat no lo salta)
            ruta_p = practica_tocada(nombre, args)
            if ruta_p:
                fila["practica"] = True
                if permiso_usuario(conv):
                    fila["practica_permiso"] = True
                else:
                    decision, motivo = "deny", MSG_PRACTICA.format(archivo=Path(ruta_p).name)
        if decision != "deny":  # 25/11: FRENO DE REESCRITURAS (el usuario: "agarra todo y remplaza todo")
            freno_r = freno_reescritura(conv, fila, str(datos.get("lastUserInput") or ""))
            if freno_r:
                decision, motivo = "deny", freno_r
        if decision != "deny":  # 13/12: MODO ARREGLO (reescritura entera o edicion grande de archivo existente)
            try:
                freno_m = freno_modo_arreglo(nombre, args, conv, fila, str(datos.get("lastUserInput") or ""))
            except Exception as ex:
                freno_m = ""
                fila["error_modo_arreglo"] = f"{type(ex).__name__}: {ex}"[:150]
            if freno_m:
                decision, motivo = "deny", freno_m
        if decision == "allow":  # 04/12: ramas (no editar en main; git commit/push segun rama)
            pedido_r = str(datos.get("lastUserInput") or "")
            freno_b = freno_rama_edicion(nombre, args, pedido_r)
            if freno_b:
                fila["freno_rama"] = True
                decision, motivo = "deny", freno_b
            else:
                dec_g, mot_g = regla_git_ramas(str(args.get("CommandLine") or args.get("command") or ""), args,
                                               pedido_r, conv, bool(zonas_libres))
                if dec_g:
                    fila["regla_git"] = dec_g
                    decision, motivo = dec_g, mot_g
        if decision != "deny" and RE_ESCRIBIR.search(nombre):  # 25/11: reglas de capas (Java MVC)
            freno_c = freno_capas(conv, ruta_de(args), args)
            if freno_c:
                fila["capas"] = True
                decision, motivo = "deny", freno_c
        if decision != "deny":  # 22/12: carpeta de proyecto NUEVA sin confirmar y ALCANCE de la tarea
            try:
                escribe_t = bool(RE_ESCRIBIR.search(nombre))
                if cmd_alcance:
                    mot_n = nova_alcance_tarea.comando(conv_t, comando_t)
                else:
                    mot_n = nova_proyectos_conv.pregunta_nuevo(conv, nombre, ruta_de(args), comando_t, escribe_t, es_sub_t)
                    if mot_n:
                        fila["proyecto_nuevo"] = True
                if mot_n:
                    decision, motivo = "deny", mot_n
                elif decision == "allow":
                    dec_al, mot_al = nova_alcance_tarea.comprobar(conv_t, escribe_t, ruta_de(args), comando_t, cwd_t)
                    if dec_al:
                        fila["alcance_tarea"] = dec_al
                        decision, motivo = dec_al, mot_al
            except Exception as ex:
                fila["error_alcance_tarea"] = f"{type(ex).__name__}: {ex}"[:150]
        if forzar_mcp and decision != "deny":  # 22/11: Registro (cambiar/borrar) y matar procesos -> siempre pregunta
            decision, motivo = "force_ask", forzar_mcp
        if etiqueta_mcp:
            fila["mcp"] = etiqueta_mcp
        via_permiso = decision == "permiso_usuario"  # 22/11: zona protegida con permiso explicito del usuario
        if via_permiso:
            decision = "allow"
            fila["permiso_usuario"] = True
        dec_gasto, motivo_gasto, info = regla_gasto(
            conv, str(datos.get("transcriptPath") or ""), nivel != "charla", raiz_real
        )
        aviso_gasto = info.pop("aviso_texto", "")
        fila.update(info)
        if decision == "allow" and dec_gasto != "allow":
            decision, motivo = dec_gasto, motivo_gasto
        rea_h = herramienta_rea_ejecuta(nombre)
        if decision == "allow" and rea_h:
            # 20/11 (Claude): REA que ejecuta/intercepta/modifica -> SIEMPRE pregunta (su propio aviso legal dice que
            # autorizar a inspeccionar no autoriza a ejecutar ni interceptar). record_build_consent: el consentimiento
            # lo da el usuario con sus palabras, nunca Nova.
            decision, motivo = "force_ask", (
                f"REA EJECUTA: Nova quiere usar '{rea_h}', que ejecuta, depura, instrumenta o modifica el programa o el "
                "dispositivo. Solo con programas tuyos o con permiso. El usuario decide.")
        if decision == "allow" and nombre == "invoke_subagent" and "asesor" in json.dumps(args).lower():
            # 20/11 (Claude, piramide del usuario): el asesor (Hydrogen xhigh) nunca arranca sin que el usuario lo sepa:
            # si no lo ha pedido el en su mensaje, pregunta; y como mucho 2 consultas por conversacion.
            previas = consultas_asesor(str(datos.get("transcriptPath") or ""))
            pedido = str(datos.get("lastUserInput") or "")
            fila["consultas_asesor"] = previas
            if previas >= 2:
                decision, motivo = "force_ask", (
                    "ASESOR: ya van 2 consultas al asesor en esta conversacion (tope). Si sigue sin salir, toca una "
                    "consulta de ventana (nova_consulta.py: Carbon -> Neon -> Opus). El usuario decide.")
            elif not re.search(r"(?i)asesor|consult|s[ií],? (cons|preg)|adelante|dale", pedido):
                decision, motivo = "force_ask", (
                    "ASESOR: Nova quiere consultar al asesor (modelo mas fuerte, solo lectura, ~50-70k del cupo "
                    "Gemini). El usuario decide.")
        if decision == "allow":
            # 07/12 (Claude, OK del usuario): LECTURAS OBLIGATORIAS por tema (nova_lecturas.py + lecturas_obligatorias.json).
            # Sin leer enteras las guias del tema no se editan archivos de trabajo ni se lanzan sus scripts.
            try:
                import nova_carriles
                import nova_lecturas

                act_l = nova_carriles.leer_estado().get(conv, {}).get("activos", [])
                tema_l, mot_l = nova_lecturas.comprobar_freno(
                    conv, nombre, args, str(datos.get("lastUserInput") or ""), act_l,
                    transcript=str(datos.get("transcriptPath") or ""))
                aviso_marca = nova_lecturas.AVISO_MARCA
                if mot_l:
                    fila["lectura_obligatoria"] = tema_l
                    decision, motivo = "deny", mot_l
            except Exception as ex:
                fila["error_lecturas"] = f"{type(ex).__name__}: {ex}"[:200]
        if decision == "allow" and leer_json(CONFIG, {}).get("atascos", True) is not False:
            # T-91 (09/12, Claude con OK del usuario): FRENO DE ATASCO. Con un bloqueo pendiente (anti-bot, captcha, permiso,
            # 403/429, EVAL inexistente...) o un paso "primero" sin cumplir ("mirate primero este video"), no se escriben
            # ENTREGABLES (docx, pdf, html, md de entrega) en la carpeta de trabajo. Lo apunta nova_atascos desde el
            # transcript (nova_hook_turno.pre); aqui solo se deniega (y solo en modo "bloqueo", como el resto).
            try:
                import nova_atascos

                nova_atascos.registrar_herramienta(conv, nombre, args)
                mot_at = nova_atascos.deny_entregable(conv, nombre, args, datos.get("workspacePaths") or [])
                if mot_at:
                    fila["atasco_freno"] = True
                    decision, motivo = "deny", mot_at
                else:
                    # ronda 2 (09/12): run_command con BypassSandbox=true tras una denegacion del sandbox en este turno =
                    # Nova se salta el sandbox sola. Se frena y se le manda preguntar al usuario (solo-lectura pasa).
                    mot_bp = nova_atascos.deny_bypass(conv, nombre, args, str(datos.get("transcriptPath") or ""))
                    if mot_bp:
                        fila["atasco_freno"] = True
                        fila["bypass_freno"] = True
                        decision, motivo = "deny", mot_bp
            except Exception as ex:
                fila["error_atascos"] = f"{type(ex).__name__}: {ex}"[:200]
        if decision == "allow" and RE_ESCRIBIR.search(nombre):
            # 20/11 (Claude): CARRILES. Si el tema de la conversacion tiene kit obligatorio y Nova va a escribir un
            # archivo de ese tema sin haberlo leido, se frena UNA vez (la segunda pasa: nunca un bucle).
            try:
                import nova_carriles

                carril = nova_carriles.pendiente_de_leer(conv, str(datos.get("transcriptPath") or ""), ruta_de(args))
                if carril:
                    fila["carril"] = carril
                    decision, motivo = "deny", (
                        f"CARRIL {carril.upper()}: antes de escribir este archivo lee el kit del tema con read_file "
                        f"(una llamada): \"{nova_carriles.kit(carril)}\". Aplica lo que dice y vuelve a intentarlo.")
                else:  # 05/12: freno del estudio de diseno (una vez por conversacion y raiz; "sin estudio" libera)
                    msg_e = nova_carriles.estudio_pendiente(conv, ruta_de(args), str(datos.get("lastUserInput") or ""))
                    if msg_e:
                        fila["estudio_diseno"] = True
                        decision, motivo = "deny", "ESTUDIO DE DISEÑO: " + msg_e
            except Exception as ex:
                fila["error_carriles"] = str(ex)[:150]
        fila["decision_calculada"] = decision
        if motivo:
            fila["motivo"] = motivo[:200]
        if decision == "allow":
            # 17/11 MODOS: dentro de su zona trabaja sola; BORRAR siempre pregunta; fuera de la zona: en CHARLA leer
            # es libre y escribir pregunta, en ENCARGO pregunta (Nova Voz lo pregunta en voz alta), en TOTAL no hay fuera.
            zona, detalle = ("dentro", "") if cmd_alcance else clasificar_encargo(nombre, args, datos, nivel_e)
            fila["zona_encargo"] = zona
            if zona == "borrar" and proy_dir and borrado_en_proyecto(args, datos, proy_dir):
                zona = "dentro"  # 26/11 noche (D2a): el director borra sus temporales dentro del proyecto o de TEMP
                fila["director_borra"] = True
            elif zona == "borrar" and borrado_en_workspace(args, datos):
                zona = "dentro"  # 29/11: sus archivos dentro del proyecto abierto en Drive (papelera de Drive 30 dias)
                fila["borra_en_proyecto"] = True
            if zona == "borrar" and zonas_libres and borrado_menor_git(nombre, args, datos, zonas_libres):
                zona = "dentro"  # 10/12 (el usuario): 1-5 archivos seguidos por git dentro de la zona libre: recuperables
                fila["borra_menor_git"] = True
            if zona == "borrar":
                decision, motivo = "force_ask", f"BORRAR: Nova quiere eliminar algo ({detalle[:160]}). El usuario decide."
            elif via_permiso:  # 22/11: el usuario lo autorizo en su mensaje -> sin clic, con copia antes
                decision, motivo = "auto_approve", ""
                copias = respaldar_protegido(tocadas_de(nombre, args))
                if copias:
                    fila["respaldo"] = copias[:3]
            elif zona == "dentro":
                decision, motivo = "auto_approve", ""
                copias = respaldar(tocadas_de(nombre, args))
                if copias:
                    fila["respaldo"] = copias[:3]
            elif nivel_verde(nombre, args) and not RE_ESCRIBIR.search(nombre):
                # en charla Y en encargo, LEER y mirar es libre aunque sea fuera de su carpeta. 29/11 (Claude, el usuario: "me
                # pidio permiso otra vez"): en encargo leer letras.js de otra web de zona_pruebas pedia clic. Claves,
                # pesados y zonas prohibidas ya se frenaron antes; escribir fuera y borrar siguen preguntando.
                decision, motivo = "auto_approve", ""
            elif nivel == "charla":
                decision, motivo = "force_ask", (
                    f"MODO CHARLA: Nova quiere crear o cambiar algo fuera de scratch y de la carpeta del chat ({detalle[:160]}). El usuario decide "
                    "(si le da un trabajo o una carpeta, pasa a ENCARGO y ya no pregunta).")
            else:
                decision, motivo = "force_ask", (
                    f"FUERA DE SU ZONA: Nova quiere tocar algo fuera de su carpeta de trabajo ({detalle[:160]}). "
                    "el usuario decide.")
            fila["decision_calculada"] = decision
        if proy_dir and decision in ("deny", "force_ask"):  # 26/11 noche (D2c): el "dale seguir" del usuario por proyecto
            patron = permiso_director(proy_dir, nombre, args, motivo)
            if patron:
                fila["permiso_director"] = patron[:80]
                decision, motivo = "auto_approve", ""
                fila["decision_calculada"] = decision
        if decision in ("allow", "auto_approve"):  # 22/12 (plan de la cuadrilla): nunca pisa un deny ni un force_ask
            try:
                import nova_cuadrilla

                mot_cq, notas_cq = nova_cuadrilla.revisar(datos, nombre, args, conv)
                if notas_cq:
                    fila["cuadrilla_notas"] = notas_cq
                if mot_cq:
                    fila["cuadrilla"] = True
                    decision, motivo = "deny", mot_cq
                    fila["decision_calculada"] = decision
            except Exception as ex:
                fila["error_cuadrilla"] = f"{type(ex).__name__}: {ex}"[:150]
        if decision == "force_ask" and (version_act := paso_actualizacion(nombre, args)):  # v4.0: solo quita PREGUNTAS suyas
            fila["actualizando"] = version_act
            decision, motivo = "auto_approve", ""
        if decision in ("deny", "force_ask") and motivo:  # 10/12: todo force_ask/deny guarda su motivo (tambien los de zona)
            fila["motivo"] = motivo[:200]
        if modo == "bloqueo" and decision != "allow":
            salida = (
                {"decision": decision, "reason": motivo}
                if motivo
                else {"decision": decision}
            )
        if salida.get("decision") == "deny" and RE_MOTIVO_PROTEGIDO.search(motivo or ""):
            try:  # 15/12 (leccion nova-007): apuntar la ruta protegida denegada para frenar el reintento
                apuntar_denegadas(conv, rutas_protegidas_de(nombre, args))
            except Exception as ex:
                fila["error_reintento"] = f"{type(ex).__name__}: {ex}"[:150]
        if decision in ("allow", "auto_approve") and not existia_antes and RE_SOBRESCRIBE.match(nombre or ""):
            apuntar_creado(conv, fila.get("ruta") or "")  # 13/12: archivo creado en esta conversacion (modo arreglo)
        if decision in ("allow", "auto_approve") and (args.get("CommandLine") or args.get("command")):
            try:  # 14/12 (Claude, QA ligero): apuntar auditorias / QA n2-n3 que SI se ejecutan (tope por mensaje del usuario)
                cmd_a = str(args.get("CommandLine") or args.get("command") or "")
                tipos_a = _qacan().tipos_auditoria(cmd_a)
                if tipos_a and conv and not _qacan().pide_cierre(str(datos.get("lastUserInput") or "")):
                    marcar_auditoria(conv, str(datos.get("lastUserInput") or ""), tipos_a)
            except Exception as ex:
                fila["error_qa_candado"] = f"{type(ex).__name__}: {ex}"[:150]
        if decision in ("allow", "auto_approve"):  # 07/12: apuntar lecturas de guias (freno de lecturas obligatorias)
            try:
                import nova_lecturas

                nova_lecturas.registrar_lectura(conv, nombre, args)
            except Exception as ex:
                fila["error_lecturas"] = f"{type(ex).__name__}: {ex}"[:200]
        if decision in ("allow", "auto_approve"):  # 04/12: aviso suave (no bloquea) de ediciones sin commit
            aviso = contar_ediciones(conv, nombre, args, str(args.get("CommandLine") or args.get("command") or ""))
            if aviso:
                fila["aviso_commit"] = True
                salida["reason"] = aviso
        if aviso_marca and decision in ("allow", "auto_approve"):  # 22/12: guia leida en otra conversacion (no bloquea)
            salida["reason"] = (salida.get("reason", "") + " " + aviso_marca).strip()
        if aviso_gasto and decision in ("allow", "auto_approve"):  # 10/12: avisos de gasto en proyecto real (no bloquean)
            salida["reason"] = (salida.get("reason", "") + " " + aviso_gasto).strip()
    except Exception as e:  # un hook roto nunca deja a Nova sin trabajar
        fila["error_hook"] = f"{type(e).__name__}: {e}"
    if proy_dir:  # 26/11 noche (D2b): frenos del director sin voz (avisa el director al acabar, pausar o parar)
        fila["director"] = str(proy_dir)[-60:]
    else:
        avisar_marina(salida)
    fila["ms"] = round((time.time() - inicio) * 1000)
    fila["decision"] = salida["decision"]
    if fila["decision"] in ("deny", "force_ask") and not fila.get("motivo"):  # 13/12: nunca sin motivo
        fila["motivo"] = ("SIN_MOTIVO(" + (",".join(f"{k}={fila[k]}" for k in ("decision_calculada", "zona_encargo", "nivel")
                                                  if fila.get(k)) or "main") + ")")[:200]
    apuntar(fila)
    # 29/11 (Claude): ensure_ascii=True. Con ensure_ascii=False la consola de Windows (cp1252) sacaba la "ñ" de
    # "prueba_diseño_nova_v1" como byte 0xF1 y Antigravity fallaba: "failed to unmarshal result from hook".
    print(json.dumps(salida, ensure_ascii=True))


if __name__ == "__main__":
    main()

