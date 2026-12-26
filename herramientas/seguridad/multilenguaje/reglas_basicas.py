"""reglas_basicas.py - reglas minimas (regex) para Go, Rust, Java, Kotlin, C#, Android y lockfiles (solo stdlib).

Sirven para que haya algo aunque falten las herramientas externas. Comentarios blanqueados; excluye dependencias y tests.
Uso desde el orquestador: revisar(p, stacks).
"""
from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import Proyecto, linea_de  # noqa: E402

REGLAS_BASICAS = {
    "GO_SQL_CONCATENADO": ("BLOQUEA", "SQL armado con Sprintf o + en Go"),
    "GO_TLS_INSEGURO": ("BLOQUEA", "InsecureSkipVerify: true"),
    "GO_EXEC_SHELL": ("BLOQUEA", "exec.Command(\"sh\",\"-c\", variable)"),
    "RUST_UNSAFE": ("NOTA", "bloque unsafe"),
    "RUST_TLS_INSEGURO": ("BLOQUEA", "danger_accept_invalid_certs(true)"),
    "RUST_EXEC_SHELL": ("BLOQUEA", "Command::new(\"sh\").arg(\"-c\").arg(variable)"),
    "JAVA_SQL_CONCATENADO": ("BLOQUEA", "SQL armado con + o String.format en Java"),
    "JAVA_DESERIALIZACION": ("AVISA", "ObjectInputStream"),
    "JAVA_EXEC": ("BLOQUEA", "Runtime.exec / ProcessBuilder con shell y variable"),
    "KOTLIN_SQL_CONCATENADO": ("BLOQUEA", "SQL armado con plantilla o + en Kotlin"),
    "KOTLIN_DESERIALIZACION": ("AVISA", "ObjectInputStream"),
    "KOTLIN_EXEC": ("BLOQUEA", "Runtime.exec con variable"),
    "CS_SQL_CONCATENADO": ("BLOQUEA", "SqlCommand con + o $\"...\""),
    "CS_BINARYFORMATTER": ("BLOQUEA", "BinaryFormatter y similares"),
    "CS_TLS_INSEGURO": ("BLOQUEA", "ServerCertificateValidationCallback => true"),
    "ANDROID_DEBUGGABLE": ("BLOQUEA", "android:debuggable=true"),
    "ANDROID_ALLOW_BACKUP": ("AVISA", "allowBackup activo o sin definir"),
    "ANDROID_CLEARTEXT": ("AVISA", "usesCleartextTraffic=true"),
    "ANDROID_EXPORTED_SIN_PERMISO": ("AVISA", "componente exportado sin android:permission"),
    "ANDROID_WEBVIEW_JS_INTERFACE": ("AVISA", "addJavascriptInterface"),
    "LOCKFILE_FALTA": ("AVISA", "dependencias sin fijar o sin lockfile (NOTA en go/rust/dotnet)"),
}

_SQL = r"(?:SELECT\s[^\"\n]*?\sFROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM)"
RX_SQL_MAS = re.compile(r'(?i)"[^"\n]*\b' + _SQL + r'\b[^"\n]*"\s*\+|\+\s*"[^"\n]*\b' + _SQL)
RX_SQL_FMT_GO = re.compile(r'(?i)Sprintf\(\s*[`"][^`"\n]*\b' + _SQL + r'\b[^`"\n]*%')
RX_SQL_FMT_JAVA = re.compile(r'(?i)(?:String\.format|\.formatted)\(\s*"[^"\n]*\b' + _SQL + r'\b[^"\n]*%')
RX_SQL_PLANTILLA_KT = re.compile(r'(?i)"[^"\n]*\b' + _SQL + r'\b[^"\n]*\$\{?\w')
RX_SQL_PLANTILLA_CS = re.compile(r'(?i)\$@?"[^"\n]*\b' + _SQL + r'\b[^"\n]*\{|string\.Format\(\s*@?"[^"\n]*\b' + _SQL + r'\b[^"\n]*\{\d')
RX_SHELLS = r'(?:sh|bash|zsh|cmd|cmd\.exe|powershell|powershell\.exe)'


def _lineas(t):
    return enumerate(t.splitlines(), 1)


def revisar(p: Proyecto, stacks: set[str]) -> None:
    if "go" in stacks:
        for rel in p.con_ext({".go"}):
            _go(p, rel, p.limpio(rel))
    if "rust" in stacks:
        for rel in p.con_ext({".rs"}):
            _rust(p, rel, p.limpio(rel))
    if stacks & {"java", "java-maven", "java-gradle", "android"}:
        for rel in p.con_ext({".java"}):
            _java(p, rel, p.limpio(rel), "JAVA")
    if stacks & {"kotlin", "android", "java-gradle"}:
        for rel in p.con_ext({".kt", ".kts"}):
            _java(p, rel, p.limpio(rel), "KOTLIN")
    if "dotnet" in stacks:
        for rel in p.con_ext({".cs"}):
            _cs(p, rel, p.limpio(rel))
    if "android" in stacks or p.hay_nombre("AndroidManifest.xml"):
        for rel in p.con_nombre("AndroidManifest.xml"):
            _manifest(p, rel)
        for rel in p.con_ext({".java", ".kt"}):
            for n, l in _lineas(p.limpio(rel)):
                if "addJavascriptInterface" in l:
                    p.add("ANDROID_WEBVIEW_JS_INTERFACE", "AVISA", rel, n, "addJavascriptInterface expone objetos Java a la pagina: limita a contenido propio y usa @JavascriptInterface")
    _lockfiles(p, stacks)


def _go(p, rel, t):
    for n, l in _lineas(t):
        if RX_SQL_FMT_GO.search(l) or RX_SQL_MAS.search(l):
            p.add("GO_SQL_CONCATENADO", "BLOQUEA", rel, n, "SQL armado con Sprintf o +: usa parametros ($1, ?)")
        if re.search(r"InsecureSkipVerify\s*:\s*true", l):
            p.add("GO_TLS_INSEGURO", "BLOQUEA", rel, n, "InsecureSkipVerify: true desactiva la verificacion TLS")
        if re.search(r'exec\.Command(?:Context)?\(\s*(?:\w+\s*,\s*)?"' + RX_SHELLS + r'"\s*,\s*"(?:-c|/c|/C|-Command)"\s*,\s*(?:[A-Za-z_]|"[^"\n]*"\s*\+|fmt\.Sprintf)', l):
            p.add("GO_EXEC_SHELL", "BLOQUEA", rel, n, "shell -c con un comando armado: pasa los argumentos por separado")


def _rust(p, rel, t):
    for n, l in _lineas(t):
        if re.search(r"\bunsafe\s*(?:\{|fn\b|impl\b|trait\b)", l):
            p.add("RUST_UNSAFE", "NOTA", rel, n, "bloque unsafe: justificalo y revisalo")
        if re.search(r"danger_accept_invalid_(?:certs|hostnames)\s*\(\s*true", l):
            p.add("RUST_TLS_INSEGURO", "BLOQUEA", rel, n, "se aceptan certificados invalidos")
    for m in re.finditer(r'Command::new\(\s*"' + RX_SHELLS + r'"\s*\)', t):
        ventana = t[m.end():m.end() + 260].split(";")[0]
        if re.search(r'"(?:-c|/c|/C)"', ventana) and re.search(r'\.arg\(\s*&?(?:format!|[A-Za-z_]\w*)|,\s*&?[A-Za-z_]\w*\s*\]', ventana):
            p.add("RUST_EXEC_SHELL", "BLOQUEA", rel, linea_de(t, m.start()), "shell -c con un comando armado: pasa los argumentos por separado")


def _java(p, rel, t, pre):
    for n, l in _lineas(t):
        if pre == "JAVA":
            if RX_SQL_MAS.search(l) or RX_SQL_FMT_JAVA.search(l):
                p.add("JAVA_SQL_CONCATENADO", "BLOQUEA", rel, n, "SQL armado con + o String.format: usa PreparedStatement")
        else:
            if RX_SQL_MAS.search(l) or RX_SQL_PLANTILLA_KT.search(l):
                p.add("KOTLIN_SQL_CONCATENADO", "BLOQUEA", rel, n, "SQL armado con plantilla o +: usa consultas con parametros")
        if re.search(r"\bObjectInputStream\s*\(", l):
            p.add(pre + "_DESERIALIZACION", "AVISA", rel, n, "ObjectInputStream: deserializacion de Java (filtra clases o usa JSON)")
        if re.search(r"Runtime\.getRuntime\(\)\s*\.exec\s*\(\s*(?!\"[^\"\n]*\"\s*[,)])", l) or \
                re.search(r'ProcessBuilder\s*\(\s*"' + RX_SHELLS + r'"\s*,\s*"(?:-c|/c|/C)"\s*,\s*(?!")', l):
            p.add(pre + "_EXEC", "BLOQUEA", rel, n, "ejecucion de comando con valor variable: lista de argumentos fija")


def _cs(p, rel, t):
    for n, l in _lineas(t):
        if RX_SQL_MAS.search(l) or RX_SQL_PLANTILLA_CS.search(l) or re.search(r"new\s+(?:Sql|MySql|Npgsql|Sqlite|Odbc|OleDb)Command\s*\(\s*(?:\$|[^\")]*\+)", l):
            p.add("CS_SQL_CONCATENADO", "BLOQUEA", rel, n, "SQL armado con texto: usa parametros (@nombre)")
        if re.search(r"\b(?:BinaryFormatter|NetDataContractSerializer|LosFormatter|SoapFormatter|ObjectStateFormatter)\b", l) and not re.match(r"\s*using\b", l):
            p.add("CS_BINARYFORMATTER", "BLOQUEA", rel, n, "formateador binario inseguro: usa System.Text.Json")
        if re.search(r"ServerCertificateValidationCallback\s*\+?=[^;]*=>\s*true|DangerousAcceptAnyServerCertificateValidator", l):
            p.add("CS_TLS_INSEGURO", "BLOQUEA", rel, n, "se aceptan todos los certificados")


def _manifest(p, rel):
    t = p.limpio(rel)
    ANS = "{http://schemas.android.com/apk/res/android}"
    for n, l in _lineas(t):
        if re.search(r'android:debuggable\s*=\s*"true"', l):
            p.add("ANDROID_DEBUGGABLE", "BLOQUEA", rel, n, "debuggable=true: la app se puede depurar y extraer en produccion")
        if re.search(r'android:usesCleartextTraffic\s*=\s*"true"', l):
            p.add("ANDROID_CLEARTEXT", "AVISA", rel, n, "trafico http sin cifrar permitido")
    m = re.search(r"<application\b[^>]*>", t, re.S)
    if m and not re.search(r'android:allowBackup\s*=\s*"false"', m.group()):
        p.add("ANDROID_ALLOW_BACKUP", "AVISA", rel, linea_de(t, m.start()), "allowBackup activo o sin definir: los datos de la app se pueden copiar")
    try:
        raiz = ET.fromstring(t.strip())
    except ET.ParseError:
        return
    app = raiz.find("application")
    if app is None:
        return
    for comp in app:
        if comp.tag not in ("activity", "activity-alias", "service", "receiver", "provider"):
            continue
        if comp.get(ANS + "exported") != "true":
            continue
        if comp.get(ANS + "permission") or comp.get(ANS + "readPermission") or comp.get(ANS + "writePermission"):
            continue
        launcher = any(a.get(ANS + "name") == "android.intent.action.MAIN" for a in comp.iter("action"))
        if launcher:
            continue
        nombre = comp.get(ANS + "name") or comp.tag
        mm = re.search(re.escape(nombre.rsplit(".", 1)[-1]), t)
        p.add("ANDROID_EXPORTED_SIN_PERMISO", "AVISA", rel, linea_de(t, mm.start()) if mm else 1,
              f"{comp.tag} {nombre} exportado sin android:permission: cualquier app puede llamarlo")


def _lockfiles(p: Proyecto, stacks):
    def en_carpeta(rel, nombre):
        d = rel.rsplit("/", 1)[0] if "/" in rel else ""
        return ((d + "/") if d else "") + nombre in p.archivos
    for rel in p.con_nombre("go.mod"):
        if re.search(r"(?m)^\s*(?:require\s|\w[\w./-]+\s+v\d)", p.leer(rel)) and not en_carpeta(rel, "go.sum"):
            p.add("LOCKFILE_FALTA", "NOTA", rel, 1, "go.mod con dependencias y sin go.sum")
    for rel in p.con_nombre("Cargo.toml"):
        t = p.leer(rel)
        carpeta = rel.rsplit("/", 1)[0] if "/" in rel else ""
        binario = "[[bin]]" in t or ((carpeta + "/" if carpeta else "") + "src/main.rs") in p.archivos
        if binario and re.search(r"(?m)^\[dependencies", t) and not en_carpeta(rel, "Cargo.lock"):
            p.add("LOCKFILE_FALTA", "NOTA", rel, 1, "binario Rust sin Cargo.lock: las versiones no quedan fijadas")
    for rel in p.archivos:
        if rel.lower().endswith((".csproj", ".fsproj")) and "PackageReference" in p.leer(rel):
            d = rel.rsplit("/", 1)[0] if "/" in rel else ""
            if ((d + "/") if d else "") + "packages.lock.json" not in p.archivos:
                p.add("LOCKFILE_FALTA", "NOTA", rel, 1, "proyecto .NET con paquetes y sin packages.lock.json (RestorePackagesWithLockFile)")
    if stacks & {"python", "flet", "pyinstaller"}:
        for rel in p.archivos:
            n = p.nombre(rel).lower()
            if n == "pyproject.toml" and "[tool.poetry" in p.leer(rel) and not en_carpeta(rel, "poetry.lock"):
                p.add("LOCKFILE_FALTA", "AVISA", rel, 1, "proyecto poetry sin poetry.lock")
            elif re.fullmatch(r"requirements.*\.txt", n):
                for i, l in _lineas(p.leer(rel)):
                    s = l.split("#")[0].strip()
                    if not s or s.startswith(("-", "git+", "http")) or "==" in s or "@" in s or "===" in s:
                        continue
                    p.add("LOCKFILE_FALTA", "AVISA", rel, i, "requirements sin versiones fijadas (usa ==, o pip-compile con hashes)")
                    break
