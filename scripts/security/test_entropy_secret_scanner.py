"""Tests del escaner de entropia: nombres e identificadores NO son claves; claves con forma real SI.

Caso real (10/12/2026): 12 falsos positivos sobre FIREBASE_API_KEY, returnSecureToken,
nextPageToken, INVALID_LOGIN_CREDENTIALS, next_page_token y valores de prueba de los tests.
Las claves falsas van troceadas para que el propio guard no bloquee este archivo.
Ejecutar: python test_entropy_secret_scanner.py
"""
import importlib.util
import sys
import tempfile
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "entropy_secret_scanner", Path(__file__).with_name("entropy_secret_scanner.py"))
esc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(esc)


def bloquea(linea: str, archivo: str = "x.py") -> bool:
    return any(h["blocking"] for h in esc.scan_line(linea, 1, Path(archivo)))


NO_BLOQUEAN = [
    'FIREBASE_API_KEY = os.getenv("FIREBASE_API_KEY")',
    'raise RuntimeError("No se ha encontrado FIREBASE_API_KEY en el archivo .env")',
    'datos = {"email": email, "password": password, "returnSecureToken": True}',
    '"next_page_token": payload.get("nextPageToken") or None,',
    'token = paginacion.get("next_page_token")',
    '"INVALID_LOGIN_CREDENTIALS": "El correo o la contrasena son incorrectos.",',
    '"id_token": "nuevo-id-token",',
    '"refresh_token": "nuevo-refresh-token",',
    # 14/12: solo bloquean los literales que son DIRECTAMENTE el valor de una asignacion sospechosa
    'token = headers.get("X-Authorization-Header-Name")',
    'auth = f"Bearer {self._token_de_sesion}"',
    'secret_path = os.path.join(base, "config_secret_dir")',
    'token_re = re.compile(r"(?:[A-Za-z0-9]{20,})")',
    'password = obtener_clave("NOMBRE_DE_LA_VARIABLE_LARGA")',
    '{"user": "u", "pass": "p", "endpoint": "http://localhost:8080/api/v1/login"}',
    'creds = {"user": "admin", "pass": "p", "tabla": "usuarios_registrados_2024"}',
    'api_key = ""',
    'password = "x"',
    'token = "abc"',
    'password = os.environ["NOMBRE_DE_LA_VARIABLE_LARGA_X"]',
    'secret_file = "/etc/aplicacion/config/secret.json"',
    'token_url = "https://servidor.example.com/oauth/token"',
    'if password == "nombre-largo-de-comparacion":',
    'auth_header = "Bearer " + "nombre_largo_de_variable_x"',
    'secret = f"{prefijo}-clave-de-la-sesion-actual"',
    # 15/12: regex de verdad con anclas siguen siendo "no secreto"
    'token_patron = "^Bearer (.+)$"',
    'password_regla = "^(?=.*[A-Z]).{8,}$"',
    'secret_formato = "^sk_live_.*$"',
]

SI_BLOQUEAN = [
    'api_key = "' + "AIza" + "SyD3x9Kq7LmPz2RtVw8YbNc4HjFg6Ue1oQa" + '"',
    'password = "' + "kT9#mQ2v" + "Lx8pZr4W" + '"',
    'secret_token = "' + "x7GhK2pQ9w" + "LmZ4tR8vN3" + '"',
    'password = "' + "mi-clave-" + "secreta-larga" + '"',
    # 14/12: formas reales con literal directo (dict, constante en mayusculas, anotacion de tipo, patron conocido)
    '"password": "' + "kT9#mQ2v" + "Lx8pZr4W" + '"',
    'AWS_SECRET_ACCESS_KEY = "' + "wJalrXUtnFEMI/K7M" + "DENG/bPxRfiCYEXA" + "MPLEKEY" + '"',
    'cliente(api_key="' + "sk-" + "proj" + "Zx8Kq2LmPz7RtVw9YbNc4HjFg" + '")',
    'aws_id = "' + "AKI" + "A" + "IOSFODNN7" + "EXAMPLE" + '"',
    'client_secret: str = "' + "x7GhK2pQ9w" + "LmZ4tR8vN3" + '"',
    "token: '" + "kT9#mQ2v" + "Lx8pZr4W" + "'",
    # 15/12: una clave real con `$` o `^` ya no se cuela como "regex"
    'password = "' + "kT9$mQ2v" + "Lx8pZr4W" + '"',
    'api_key = "' + "^Gh7kQ2p" + "Lx9mZr4W" + '"',
    'secret = "' + "Zr4$Lx8^" + "pQ9wTm3K" + '"',
    'token = "' + "x7GhK2pQ9w" + "LmZ4tR8vN3$" + '"',
]

# 15/12 (Claude, revisor): URLs de BD de ejemplo. Se montan por partes para que el guard no bloquee este archivo.
# 16/12: solo cuenta la CONTRASENA: si es un marcador, no bloquea en NINGUN archivo; si es real, bloquea en todos (tests y .md incluidos).
_AR = "@"
URL_RELLENO = [
    "DATABASE_URL=postgres://user:pass" + _AR + "localhost/db",
    "DATABASE_URL=postgresql://usuario:clave" + _AR + "127.0.0.1:5432/app",
    "MONGO_URL=mongodb://<usuario>:<clave>" + _AR + "mongo:27017/app",
    "DB=mysql://${DB_USER}:${DB_PASS}" + _AR + "db/app",
    "DB=postgres://example:changeme" + _AR + "example.com/db",
]
# marcadores de contrasena (16/12), probados con usuario y host normales
MARCADORES = ["pass", "password", "contrasena", "CONTRASENA", "contrase\u00f1a", "xxx", "xxxx", "XXXX", "changeme", "<password>",
              "<...>", "${DB_PASSWORD}", "{password}", "{{ db_pass }}", "%(password)s", "USUARIO:CONTRASENA".split(":")[1]]
URL_MARCADOR = [("DB=mysql://cerca:" + m + _AR + "db:3306/cerca") for m in MARCADORES] + [
    "DB=postgres://USUARIO:CONTRASENA" + _AR + "host/db",
    "DB=postgres://admin_prod:pass" + _AR + "db.miempresa.com/db",
    "DB=postgres://user:pass" + _AR + "10.0.0.5/db",
]
NOMBRES_CUALQUIERA = (".env.example", "config.sample", "docker.env.template", "config.env", "settings.py", "docker-compose.yml",
                      "tests/test_db.py", "docs/LEEME.md", "README.md", "tests/ejemplo.md")
MARCADOR_PASA = [(u, n) for u in URL_RELLENO + URL_MARCADOR for n in NOMBRES_CUALQUIERA]
# contrasenas reales: bloquean siempre (tambien en tests y .md), aunque el usuario o el host sean de relleno
URL_REAL = [
    "DB=mysql://cerca:" + "Xk9#pQ2vLm" + _AR + "db:3306/cerca",
    "DB=postgres://u:" + "s3cr3tP4ss" + _AR + "host/db",
    "DATABASE_URL=postgres://user:" + "kT9mQ2vLx8pZ" + _AR + "localhost/db",
    "DATABASE_URL=postgresql://user:" + "Xq8$rT2mLp" + _AR + "db/app",
    "DATABASE_URL=mongodb+srv://user:" + "Zr4Lx8pQ9w" + _AR + "cluster0.ab1cd.mongodb.net",
    "DB=postgres://example:" + "password123" + _AR + "example.com/db",  # parecida a un marcador, pero no lo es
    # dos URLs en la misma linea: la de relleno no tapa la real
    "A=postgres://user:pass" + _AR + "localhost/a B=postgres://user:" + "kT9mQ2vLx8" + _AR + "localhost/b",
]
REAL_BLOQUEA = [(u, n) for u in URL_REAL for n in NOMBRES_CUALQUIERA]


def main() -> int:
    fallos = 0
    for l in NO_BLOQUEAN:
        if bloquea(l):
            fallos += 1
            print("FALLO (no deberia bloquear):", l[:60])
    for l in SI_BLOQUEAN:
        if not bloquea(l):
            fallos += 1
            print("FALLO (deberia bloquear):", l[:20])
    for l, n in MARCADOR_PASA:
        if bloquea(l, n):
            fallos += 1
            print("FALLO (contrasena marcador deberia pasar):", n, l[:40])
    for l, n in REAL_BLOQUEA:
        if not bloquea(l, n):
            fallos += 1
            print("FALLO (contrasena real deberia bloquear):", n, l[:20])
    # el .env real se bloquea entero por nombre, aunque lleve la URL de relleno
    with tempfile.TemporaryDirectory() as d:
        env = Path(d) / ".env"
        env.write_text(URL_RELLENO[0] + "\n", encoding="utf-8")
        if not any(h["blocking"] for h in esc.scan_file(env, Path(d), [])):
            fallos += 1
            print("FALLO (.env real deberia bloquear)")
        ejemplo = Path(d) / ".env.example"
        ejemplo.write_text(URL_RELLENO[0] + "\n", encoding="utf-8")
        if any(h["blocking"] for h in esc.scan_file(ejemplo, Path(d), [])):
            fallos += 1
            print("FALLO (.env.example de relleno deberia pasar)")
    # 17/12 (PHP/Laravel): reglas de validacion y trozos de codigo entre literales no dan ni AVISO; una clave real en PHP sigue bloqueando
    php_nada = ["'adjunto' => 'required|file|mimes:pdf,png|max:2048',", "return ['titulo' => 'required|string|max:120', 'cuerpo' => 'required'];",
                "Route::post('/login', [NotaController::class, 'registrar'])->middleware('throttle:login');"]
    for l in php_nada:
        if esc.scan_line(l, 1, Path("x.php")):
            fallos += 1
            print("FALLO (PHP normal no deberia dar ni aviso):", l[:50])
    if not bloquea("'password' => '" + "kT9#mQ2v" + "Lx8pZr4W" + "',", "config.php"):
        fallos += 1
        print("FALLO (clave real en PHP deberia bloquear)")
    # 17/12: con la salida en cp1252 (tuberia de Windows) el escaner ya no se cae con nombres con flechas o acentos
    import os
    import subprocess
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "Informe \u2192 caf\u00e9.docx").write_text("x\n", encoding="utf-8")
        r = subprocess.run([sys.executable, str(Path(esc.__file__)), "--path", d], capture_output=True, env=dict(os.environ, PYTHONIOENCODING="cp1252"))
        if r.returncode != 0 or b"UnicodeEncodeError" in r.stderr:
            fallos += 1
            print("FALLO (cp1252 no deberia romper el escaner):", r.stderr[-200:])
    total = len(NO_BLOQUEAN) + len(SI_BLOQUEAN) + len(MARCADOR_PASA) + len(REAL_BLOQUEA) + 2 + len(php_nada) + 2
    print(f"{total - fallos}/{total} OK")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
