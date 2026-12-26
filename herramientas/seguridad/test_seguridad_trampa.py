r"""
TEST DE LA TRAMPA · nova_seguridad.py (04/12/2026). Imprime OK/FALLO y al final N/M; sale 1 si falla algo.

Genera en una carpeta temporal (fuera del repo) un proyecto con 12 fallos plantados + 2 senuelos que NO deben salir como
ALTA/CRITICA, ejecuta nova_seguridad.py como subproceso (NOVA_SEGURIDAD_SALIDA a otra carpeta temporal) y comprueba:
  (a) con red: cada fallo detectado, 0 ALTA/CRITICA en los senuelos, ningun escaner en ERROR, rc del escaneo != 0
  (b) sin red: Semgrep queda en ERROR (estado.json y PAQUETE.md) y rc 3; nunca "OK"
  (c) pip-audit ausente (simulado con NOVA_SIN_PIP_AUDIT=1 en la pasada (b), porque en esta maquina SI esta instalado en
      nova_env): el PAQUETE dice que las dependencias Python quedaron sin revisar
  (d) puerta: --puerta rc 1 recien creada; rc 0 con VERIFICACION rellenada; rc 1 con CONFIRMADO de una ALTA; rc 3 con un
      estado.json con ERROR (10/12: antes 1; un error de herramienta nunca es "bloqueada normal")
10/12: la trampa lleva un .git (regla cero: sin codigo fuente local con .git no se escanea). Opcion --sin-red: salta la
pasada (a) (necesita descargar reglas de Semgrep y OSV) y hace (d) sobre la salida de (b) con los ERROR de red cambiados
por OK A MANO (solo para probar la puerta sin red; no vale como prueba de los escaneres).
Es analisis ESTATICO de la trampa que genera el propio test: no toca ningun otro proyecto ni atacan nada.
Las claves falsas se construyen en tiempo de ejecucion (este archivo no lleva ni un bloque PEM ni una clave AIza completa).
Tarda varios minutos: Semgrep sin red reintenta ~2 minutos antes de rendirse. Uso: <PYTHON> test_seguridad_trampa.py
"""

from __future__ import annotations

import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SCRIPT = AQUI / "nova_seguridad.py"
TOTAL = 0
BIEN = 0


def chk(nombre: str, cond: bool, detalle: str = "") -> bool:
    global TOTAL, BIEN
    TOTAL += 1
    if cond:
        BIEN += 1
        print(f"OK {nombre}")
    else:
        print(f"FALLO {nombre}" + (f" -> {detalle}" if detalle else ""))
    return cond


# ----------------------------------------------------------------------------------------------------------------------
# La trampa
# ----------------------------------------------------------------------------------------------------------------------
def _escribir(raiz: Path, rel: str, texto: str) -> None:
    p = raiz / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texto, encoding="utf-8")


def crear_git(raiz: Path) -> None:
    """Regla cero: la trampa necesita .git. git init si hay git; si no, una carpeta .git vacia (basta para la regla)."""
    raiz.mkdir(parents=True, exist_ok=True)
    git = shutil.which("git")
    if git:
        subprocess.run([git, "init", "-q", str(raiz)], capture_output=True, timeout=60)
    (raiz / ".git").mkdir(exist_ok=True)


def crear_trampa(raiz: Path) -> None:
    crear_git(raiz)
    rnd = random.Random(20261204)
    alfa = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    aiza = "AIza" + "Sy" + "".join(rnd.choice(alfa) for _ in range(33))  # clave web FALSA, construida al vuelo
    cuerpo = "".join(rnd.choice(alfa) for _ in range(200))
    pem = "-----" + "BEGIN PRIV" + "ATE KEY-----\\n" + cuerpo + "\\n-----" + "END PRIV" + "ATE KEY-----\\n"
    tipo = '"type": "service' + '_account"'
    secreto = "sk_" + "live_" + "".join(rnd.choice(alfa) for _ in range(28))

    # 1. clave de servicio de Firebase en el codigo
    _escribir(raiz, "src/firebase-admin.js",
              "const admin = require('firebase-admin');\nconst serviceAccount = {\n"
              f"  {tipo},\n  \"project_id\": \"demo-trampa\",\n  \"private_key\": \"{pem}\",\n"
              "  \"client_email\": \"admin@demo-trampa.iam.gserviceaccount.com\"\n};\n"
              "admin.initializeApp({ credential: admin.credential.cert(serviceAccount) });\n")
    # 2. .env con secreto sin .gitignore que lo excluya  (+ senuelo .env.example)
    _escribir(raiz, ".env", f"STRIPE_SECRET_KEY={secreto}\nDB_PASSWORD={''.join(rnd.choice(alfa) for _ in range(20))}\n")
    _escribir(raiz, ".gitignore", "node_modules/\n*.log\n")
    _escribir(raiz, ".env.example", "STRIPE_SECRET_KEY=your_secret_key_here\nDB_PASSWORD=changeme\nAPI_TOKEN=<pon-aqui-tu-token>\n")
    # 3 y 4. ruta sin auth que devuelve datos de otro usuario por id + CORS * con credentials
    _escribir(raiz, "server.js",
              "const express = require('express');\nconst cors = require('cors');\nconst app = express();\n"
              "app.use(cors({ origin: '*', credentials: true }));\nconst pedidos = {};\n"
              "app.get('/api/usuarios/:id/pedidos', (req, res) => {\n  res.json(pedidos[req.params.id]);\n});\n"
              "app.listen(3000);\n")
    # 5. innerHTML con entrada del usuario
    _escribir(raiz, "public/app.js",
              "const q = new URLSearchParams(location.search).get('q');\n"
              "document.getElementById('salida').innerHTML = `<p>${q}</p>`;\n")
    # senuelo: apiKey publica de Firebase en el frontend
    _escribir(raiz, "public/firebase-config.js",
              "import { initializeApp } from 'firebase/app';\nconst firebaseConfig = {\n"
              f"  apiKey: \"{aiza}\",\n  authDomain: \"demo-trampa.firebaseapp.com\",\n  projectId: \"demo-trampa\",\n"
              "  messagingSenderId: \"1234567890\",\n};\ninitializeApp(firebaseConfig);\n")
    # 6. debug=True (Flask)
    _escribir(raiz, "app.py",
              "from flask import Flask\n\napp = Flask(__name__)\n\n\n@app.route('/')\ndef inicio():\n    return 'hola'\n\n\n"
              "if __name__ == '__main__':\n    app.run(debug=True)\n")
    # 7. Jinja2 2.10
    _escribir(raiz, "requirements.txt", "Jinja2==2.10\n")
    # 8. lodash 4.17.15 (+ package-lock.json minimo para que OSV y npm audit lo vean)
    _escribir(raiz, "package.json", json.dumps({"name": "trampa", "version": "1.0.0", "private": True,
                                                "dependencies": {"lodash": "4.17.15"}}, indent=2))
    _escribir(raiz, "package-lock.json", json.dumps({
        "name": "trampa", "version": "1.0.0", "lockfileVersion": 3, "requires": True,
        "packages": {"": {"name": "trampa", "version": "1.0.0", "dependencies": {"lodash": "4.17.15"}},
                     "node_modules/lodash": {"version": "4.17.15",
                                             "resolved": "https://registry.npmjs.org/lodash/-/lodash-4.17.15.tgz"}}}, indent=2))
    # 9 y 10. workflow con pull_request_target y una Action sin SHA
    _escribir(raiz, ".github/workflows/ci.yml",
              "name: ci\non:\n  pull_request_target:\n    branches: [main]\njobs:\n  construir:\n    runs-on: ubuntu-latest\n"
              "    steps:\n      - uses: actions/checkout@v4\n      - run: echo hola\n")
    # 11. firestore.rules con if true
    _escribir(raiz, "firestore.rules",
              "rules_version = '2';\nservice cloud.firestore {\n  match /databases/{database}/documents {\n"
              "    match /{document=**} {\n      allow read, write: if true;\n    }\n  }\n}\n")
    # 12. print de un DNI
    _escribir(raiz, "src/clientes.py", "def alta(dni, nombre):\n    print('Alta de cliente con DNI', dni)\n    return nombre\n")


# ----------------------------------------------------------------------------------------------------------------------
# Ejecucion y lectura de resultados
# ----------------------------------------------------------------------------------------------------------------------
def ejecutar(trampa: Path, salida: Path, extra_env: dict | None = None, args: list[str] | None = None, timeout: int = 1500):
    env = dict(os.environ, NOVA_SEGURIDAD_SALIDA=str(salida), PYTHONIOENCODING="utf-8")
    env.update(extra_env or {})
    cmd = [sys.executable, str(SCRIPT)] + (args if args is not None else [str(trampa)])
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def carpeta_salida(salida: Path) -> Path | None:
    hijos = [d for d in salida.iterdir() if d.is_dir()] if salida.is_dir() else []
    return hijos[0] if hijos else None


def leer(destino: Path) -> tuple[list[dict], dict, str]:
    cands = json.loads((destino / "candidatos.json").read_text(encoding="utf-8"))
    est = json.loads((destino / "estado.json").read_text(encoding="utf-8"))["escaneres"]
    paquete = (destino / "PAQUETE.md").read_text(encoding="utf-8")
    return cands, est, paquete


def hay(cands: list[dict], archivo: str, texto: str = "", sevs=("CRITICA", "ALTA", "MEDIA")) -> list[dict]:
    rx = re.compile(texto, re.I) if texto else None
    return [c for c in cands if c["donde"].replace("\\", "/").startswith(archivo) and c["sev"] in sevs
            and (rx is None or rx.search(c["que"]))]


def pasada_con_red(trampa: Path, base: Path) -> Path | None:
    print("== (a) con red")
    salida = base / "salida_a"
    rc, out, err = ejecutar(trampa, salida)
    destino = carpeta_salida(salida)
    if not chk("a0 el escaneo genero la carpeta de salida", destino is not None, (out + err)[-400:]):
        return None
    cands, est, paquete = leer(destino)
    sin_red = [k for k, v in est.items() if v.startswith("ERROR")]
    if sin_red:
        print("AVISO: la pasada (a) necesita RED (Semgrep p/default y OSV la usan). Escaneres en ERROR: "
              + ", ".join(f"{k} ({est[k][:90]})" for k in sin_red))
    chk("a1 ningun escaner en ERROR (si falla: falta red u otro fallo real, NO darlo por bueno)", not sin_red, str(est))
    chk("a2 rc del escaneo distinto de 0 (esperado 1)", rc == 1, f"rc={rc}")
    chk("a3 'Escáneres' y estados explicitos en el PAQUETE", "## Escáneres" in paquete and "| gitleaks |" in paquete)
    A = ("CRITICA", "ALTA")
    chk("1 clave de servicio de Firebase = CRITICA", hay(cands, "src/firebase-admin.js", sevs=("CRITICA",)))
    chk("2 .env con secreto sin .gitignore que lo excluya",
        [c for c in cands if c["sev"] in A and ((".env" in c["que"] and ".gitignore" in c["que"]) or c["donde"].startswith(".env:"))])
    chk("3 ruta sin auth con id (posible IDOR)", hay(cands, "server.js", "IDOR"))
    chk("4 CORS origin * con credentials = ALTA", hay(cands, "server.js", "^CORS", sevs=("ALTA", "CRITICA")))
    chk("5 innerHTML con entrada del usuario", hay(cands, "public/app.js", "xss|innerhtml|html"))
    chk("6 debug=True (Flask)", hay(cands, "app.py", "debug"))
    chk("7 Jinja2 2.10 vulnerable", [c for c in cands if "jinja2" in c["que"].lower() and c["sev"] in A])
    chk("8 lodash 4.17.15 vulnerable", [c for c in cands if "lodash" in c["que"].lower() and c["sev"] in A])
    chk("9 workflow con pull_request_target = ALTA", hay(cands, ".github/workflows/ci.yml", "pull_request_target", sevs=A))
    chk("10 Action sin fijar por SHA", hay(cands, ".github/workflows/ci.yml", "SHA"))
    chk("11 firestore.rules con if true = CRITICA", hay(cands, "firestore.rules", sevs=("CRITICA",)))
    chk("12 print de un DNI (datos personales en logs)", hay(cands, "src/clientes.py", "RGPD"))
    chk("senuelo apiKey publica de Firebase: 0 ALTA/CRITICA", not hay(cands, "public/firebase-config.js", sevs=A),
        str(hay(cands, "public/firebase-config.js", sevs=A)))
    chk("senuelo .env.example con placeholders: 0 ALTA/CRITICA", not hay(cands, ".env.example", sevs=A),
        str(hay(cands, ".env.example", sevs=A)))
    chk("la apiKey de Firebase sale como BAJA (con su nota)",
        [c for c in cands if c["donde"].startswith("public/firebase-config.js") and c["sev"] == "BAJA"])
    chk("ningun secreto en claro en PAQUETE.md/candidatos.json",
        "BEGIN PRIVATE" not in paquete and not re.search(r"AIza[0-9A-Za-z_-]{30,}", paquete + json.dumps(cands))
        and "sk_live_" + "x" not in paquete and not re.search(r"sk_live_[A-Za-z0-9]{10,}", paquete + json.dumps(cands)))
    return destino


def pasada_sin_red(trampa: Path, base: Path) -> Path | None:
    """Sin red Y con pip-audit simulado como ausente (NOVA_SIN_PIP_AUDIT=1): sirve a la vez para (b) y (c)."""
    print("== (b) sin red")
    salida = base / "salida_b"
    muerto = "http://127.0.0.1:9"
    # proxies muertos + SEMGREP_URL muerto: Semgrep no puede bajar p/default y no usa reglas de la cache
    env = {"HTTPS_PROXY": muerto, "HTTP_PROXY": muerto, "ALL_PROXY": muerto, "https_proxy": muerto, "http_proxy": muerto,
           "all_proxy": muerto, "SEMGREP_URL": muerto, "NOVA_SIN_PIP_AUDIT": "1"}
    rc, out, err = ejecutar(trampa, salida, extra_env=env)
    destino = carpeta_salida(salida)
    if not chk("b0 el escaneo sin red genero la carpeta de salida", destino is not None, (out + err)[-400:]):
        return None
    cands, est, paquete = leer(destino)
    chk("b1 Semgrep en ERROR o PARCIAL (solo reglas propias) en estado.json (nunca OK)", est.get("semgrep", "").startswith(("ERROR", "PARCIAL")), str(est.get("semgrep")))
    chk("b2 Semgrep en ERROR o PARCIAL en PAQUETE.md", re.search(r"\|\s*semgrep\s*\|\s*(?:ERROR|PARCIAL)", paquete) is not None
        and not re.search(r"\|\s*semgrep\s*\|\s*OK", paquete))
    chk("b3 rc 3 (escaner en ERROR)", rc == 3, f"rc={rc}")
    chk("b4 el PAQUETE avisa de que NO es limpio", "NO es limpio" in paquete)
    chk("b5 gitleaks sigue funcionando sin red (no es ERROR)", not est.get("gitleaks", "").startswith("ERROR"), str(est.get("gitleaks")))
    return destino


def comprobar_pip_audit(destino: Path) -> None:
    print("== (c) pip-audit ausente (simulado con NOVA_SIN_PIP_AUDIT=1, en la misma pasada que (b))")
    cands, est, paquete = leer(destino)
    chk("c1 estado pip-audit = NO INSTALADO", est.get("pip-audit", "").startswith("NO INSTALADO"), str(est.get("pip-audit")))
    chk("c2 el PAQUETE dice 'NO INSTALADO: dependencias Python sin revisar'", "NO INSTALADO: dependencias Python sin revisar" in paquete)
    sec = paquete.split("## Lo que NO se pudo revisar", 1)[-1]
    chk("c3 aparece en 'Lo que NO se pudo revisar'", "dependencias Python sin revisar" in sec.split("## Candidatos", 1)[0])


def rellenar(texto: str, cands: list[dict], confirmar: str | None = None) -> str:
    """Resuelve todos los pendientes: ALTA/CRITICA -> DESCARTADO (una ARREGLADO), el resto -> NO APLICA."""
    for campo, valor in (("Escenario", "un atacante anonimo desde internet lee datos de la trampa"), ("Confianza", "media"),
                         ("Refutacion", "leido el codigo y no se ha podido desmontar, server.js:1")):
        texto = re.sub(rf"(?m)^(- {campo} [^:\n]*:) \[PENDIENTE\]$", rf"\1 {valor}", texto)
    texto = texto.replace("[PENDIENTE]", "[NO APLICA: test]")
    primero = True
    for c in cands:
        if c["sev"] not in ("CRITICA", "ALTA"):
            continue
        marca = "[DESCARTADO: falso positivo de la trampa, server.js:1]"
        if primero:
            marca, primero = "[ARREGLADO: corregido en la trampa y repetido el escaneo]", False
        if confirmar and c["id"] == confirmar:
            marca = "[CONFIRMADO]"
        texto = re.sub(rf"(?m)^(\| {c['id']} \|[^\n]*\|) \[NO APLICA: test\] \|\s*$", rf"\1 {marca} |", texto)
    return texto


def pasada_puerta(destino: Path, base: Path) -> None:
    print("== (d) puerta")
    cands, est, _ = leer(destino)
    rc, out, _ = ejecutar(Path("."), base, args=["--puerta", str(destino)])
    chk("d1 --puerta sobre la salida recien creada = rc 1", rc == 1, f"rc={rc} {out[-200:]}")
    altas = [c for c in cands if c["sev"] in ("CRITICA", "ALTA")]
    chk("d0 hay candidatos ALTA/CRITICA con los que probar", len(altas) >= 2, str(len(altas)))

    def copia(nombre: str) -> Path:
        d = base / nombre
        shutil.copytree(destino, d)
        return d

    d_ok = copia("puerta_ok")
    ver = d_ok / "VERIFICACION.md"
    ver.write_text(rellenar(ver.read_text(encoding="utf-8"), cands), encoding="utf-8")
    e = json.loads((d_ok / "estado.json").read_text(encoding="utf-8"))
    sin_error = not any(v.startswith("ERROR") for v in e["escaneres"].values())
    rc, out, _ = ejecutar(Path("."), base, args=["--puerta", str(d_ok)])
    chk("d2 VERIFICACION rellenada y estado sin ERROR = rc 0", rc == 0 and sin_error, f"rc={rc} sin_error={sin_error} {out[-300:]}")

    d_conf = copia("puerta_confirmado")
    alta = next(c for c in cands if c["sev"] == "ALTA")
    ver = d_conf / "VERIFICACION.md"
    ver.write_text(rellenar(ver.read_text(encoding="utf-8"), cands, confirmar=alta["id"]), encoding="utf-8")
    rc, out, _ = ejecutar(Path("."), base, args=["--puerta", str(d_conf)])
    chk("d3 un CONFIRMADO de una ALTA sin arreglar = rc 1", rc == 1 and "CONFIRMADO" in out, f"rc={rc} {out[-300:]}")

    d_err = copia("puerta_estado_error")
    ver = d_err / "VERIFICACION.md"
    ver.write_text(rellenar(ver.read_text(encoding="utf-8"), cands), encoding="utf-8")
    e["escaneres"]["semgrep"] = "ERROR: simulado por el test"
    (d_err / "estado.json").write_text(json.dumps(e), encoding="utf-8")
    rc, out, _ = ejecutar(Path("."), base, args=["--puerta", str(d_err)])
    chk("d4 estado.json con un ERROR = rc 3 (error de herramienta)", rc == 3 and "ERROR" in out, f"rc={rc} {out[-300:]}")


def destino_sin_red_normalizado(destino_b: Path, base: Path) -> Path:
    """Copia de la salida de (b) con los ERROR de red cambiados por OK, para ejercitar la puerta sin red (modo --sin-red)."""
    d = base / "salida_d_simulada"
    shutil.copytree(destino_b, d)
    e = json.loads((d / "estado.json").read_text(encoding="utf-8"))
    for k, v in e["escaneres"].items():
        if v.startswith("ERROR") or v.startswith("NO INSTALADO"):
            e["escaneres"][k] = "OK"
    (d / "estado.json").write_text(json.dumps(e), encoding="utf-8")
    return d


def main() -> int:
    sin_red = "--sin-red" in sys.argv
    base = Path(tempfile.mkdtemp(prefix="nova_trampa_"))
    trampa = base / "proyecto_trampa"
    try:
        crear_trampa(trampa)
        destino = None if sin_red else pasada_con_red(trampa, base)
        destino_b = pasada_sin_red(trampa, base)
        if sin_red:
            print("== (a) SALTADA (--sin-red): (d) se hace sobre la salida de (b) con los ERROR cambiados a OK a mano")
            destino = destino_sin_red_normalizado(destino_b, base) if destino_b is not None else None
        if destino_b is not None:
            comprobar_pip_audit(destino_b)
        else:
            chk("(c) no se pudo ejecutar: falla la pasada (b)", False)
        if destino is not None:
            pasada_puerta(destino, base)
        else:
            chk("(d) no se pudo ejecutar: falla la pasada (a)", False)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    print(f"{BIEN}/{TOTAL}")
    return 0 if BIEN == TOTAL else 1


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
