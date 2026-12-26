"""04/12 (Claude, a pedido del usuario): pruebas del freno de reescrituras (sin 'soltada', tambien edit_file/replace) y de las
reglas de ramas git (no editar en main, commit local solo en nova/*, push y demas piden OK, aviso de commit).
Ejecutar: PYTHONIOENCODING=utf-8 python test_hook_reescritura_ramas.py   (repos temporales en %TEMP%)."""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"  # 13/12: las pruebas no ensucian telemetria_hooks.jsonl
import json
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

AQUI = Path(__file__).resolve().parent
HOOK = str(AQUI / "nova_hook.py")
ESTADO = AQUI / ".nova_hooks_estado.json"
BASE = Path(tempfile.mkdtemp(prefix="nova_rr_"))
WS = [str(BASE)]
PREFIJO = "prueba-rr-" + uuid.uuid4().hex[:6]
CONVS = []


def llamar(tool, args, pedido="", conv=None):
    conv = conv or f"{PREFIJO}-{len(CONVS)}"
    CONVS.append(conv)
    d = {"toolCall": {"name": tool, "args": args}, "conversationId": conv, "workspacePaths": WS, "lastUserInput": pedido}
    r = subprocess.run([sys.executable, HOOK], input=json.dumps(d).encode(), capture_output=True, timeout=60)
    try:
        return json.loads(r.stdout.decode("utf-8"))
    except Exception as ex:  # noqa: BLE001
        return {"decision": f"SALIDA INVALIDA: {ex}", "reason": r.stderr.decode("utf-8", "replace")[:200]}


def git(carpeta, *a):
    subprocess.run(["git", "-C", str(carpeta), *a], check=True, capture_output=True)


def repo(nombre, rama):
    d = BASE / nombre
    d.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", rama, str(d)], check=True)
    return d


def codigo(n=100, prefijo="x"):
    return "\n".join(f"{prefijo}{i} = {i}  # linea {i}" for i in range(n)) + "\n"


total = ok = 0


def verifica(nombre, salida, quiero, motivo_contiene=""):
    """quiero: deny | force_ask | libre (ni deny ni force_ask) | auto (auto_approve/allow)"""
    global total, ok
    dec, mot = salida.get("decision", ""), salida.get("reason", "")
    if quiero == "libre":
        bien = dec not in ("deny", "force_ask") and not dec.startswith("SALIDA")
    else:
        bien = dec == quiero
    if bien and motivo_contiene:
        bien = motivo_contiene.lower() in mot.lower()
    total += 1
    ok += bien
    print(("OK " if bien else "MAL"), nombre, "->", dec, "" if bien else f"| {mot[:200]}")


# ---------------------------------------------------------------- A) freno de reescrituras
plano = BASE / "plano"
plano.mkdir()
f_py = plano / "app.py"
viejo = codigo(100)
f_py.write_text(viejo, encoding="utf-8")
lineas = viejo.splitlines()
nuevo_5 = "\n".join(("CAMBIADA = 1" if i % 20 == 0 else l) for i, l in enumerate(lineas)) + "\n"  # 5 lineas cambiadas

verifica("edit_file parcial (3 lineas de 100)", llamar("edit_file", {
    "Path": str(f_py), "Target": "\n".join(lineas[10:13]), "Replacement": "a = 1\nb = 2\nc = 3"}), "libre")
# 13/12 (Claude, OK del usuario): MODO ARREGLO. Antes estos dos pasaban; ahora una edicion > LIMITE_CAMBIO (35 %) y la
# reescritura entera de un archivo existente se deniegan ("arregla solo el fallo").
verifica("edit_file parcial grande (50 % del archivo, 25 lineas nuevas) -> modo arreglo", llamar("edit_file", {
    "Path": str(f_py), "Target": "\n".join(lineas[:50]), "Replacement": codigo(50, "n")}), "deny", "MODO ARREGLO")
for vez in (1, 2):
    verifica(f"edit_file que reescribe todo el .py (5 cambios), vez {vez}", llamar("edit_file", {
        "Path": str(f_py), "Target": viejo, "Replacement": nuevo_5}, conv=f"{PREFIJO}-fijo"), "deny", "reescrib")
verifica("replace_file_content que reescribe todo (TargetContent/ReplacementContent)", llamar("replace_file_content", {
    "TargetFile": str(f_py), "TargetContent": viejo, "ReplacementContent": nuevo_5}), "deny", "reescrib")
verifica("multi_replace_file_content con chunks que cubren todo el archivo", llamar("multi_replace_file_content", {
    "TargetFile": str(f_py), "ReplacementChunks": [
        {"TargetContent": "\n".join(lineas[:50]), "ReplacementContent": "\n".join(nuevo_5.splitlines()[:50])},
        {"TargetContent": "\n".join(lineas[50:]), "ReplacementContent": "\n".join(nuevo_5.splitlines()[50:])}]}),
    "deny", "reescrib")
verifica("edit_file con pedido 'reescribe el archivo entero'", llamar("edit_file", {
    "Path": str(f_py), "Target": viejo, "Replacement": nuevo_5}, pedido="reescribe el archivo entero"), "libre")
for vez in (1, 2):
    verifica(f"write_file que sobrescribe el .py de 100 lineas (5 cambios), vez {vez}", llamar("write_file", {
        "path": str(f_py), "content": nuevo_5}, conv=f"{PREFIJO}-fijo2"), "deny", "reescrib")
verifica("write_file con pedido 'reescribe el archivo entero'", llamar("write_file", {
    "path": str(f_py), "content": nuevo_5}, pedido="reescribe el archivo entero"), "libre")
verifica("write_file de archivo NUEVO (100 lineas)", llamar("write_file", {
    "path": str(plano / "nuevo.py"), "content": codigo(100)}), "libre")
verifica("write_file que cambia casi todo (>30 %) -> modo arreglo", llamar("write_file", {
    "path": str(f_py), "content": codigo(100, "z")}), "deny", "MODO ARREGLO")

md = plano / "notas.md"
md_viejo = "\n".join(f"- punto {i}" for i in range(60)) + "\n"
md.write_text(md_viejo, encoding="utf-8")
md_nuevo = md_viejo.replace("- punto 5\n", "- cambiado A\n").replace("- punto 40\n", "- cambiado B\n")
verifica(".md de 60 lineas reescrito con 2 cambios (write_file)", llamar("write_file", {
    "path": str(md), "content": md_nuevo}), "deny", "reescrib")
verifica(".md de 60 lineas: edit_file con Target = todo el archivo", llamar("edit_file", {
    "Path": str(md), "Target": md_viejo, "Replacement": md_nuevo}), "deny", "reescrib")
verifica(".md: edit_file de 2 lineas", llamar("edit_file", {
    "Path": str(md), "Target": "- punto 5", "Replacement": "- cambiado A"}), "libre")
js = plano / "datos.json"
js.write_text(json.dumps({f"k{i}": i for i in range(60)}, indent=1), encoding="utf-8")
js_nuevo = js.read_text(encoding="utf-8").replace('"k3": 3', '"k3": 33')
verifica(".json de 60+ lineas reescrito con 1 cambio", llamar("write_file", {
    "path": str(js), "content": js_nuevo}), "deny", "reescrib")
txt = plano / "corto.py"
txt.write_text(codigo(15), encoding="utf-8")  # 13/12: pequeno = menos de MIN_LINEAS_FRENO (20) de orquestador.py
verifica("archivo corto (15 lineas) reescrito: no se frena", llamar("write_file", {
    "path": str(txt), "content": codigo(15).replace("x1 =", "y1 =")}), "libre")

# ---------------------------------------------------------------- B1) ramas: editar
r_main = repo("r_main", "main")
r_nova = repo("r_nova", "nova/arreglo-login")
r_feat = repo("r_feat", "feature/login")
r_dev = repo("r_dev", "develop")
r_det = repo("r_det", "main")
(r_det / ".git" / "HEAD").write_text("0123456789abcdef0123456789abcdef01234567\n", encoding="utf-8")
sin_git = BASE / "sin_git"
sin_git.mkdir()
for d in (r_main, r_nova, r_feat, r_dev, r_det, sin_git):
    (d / "a.py").write_text("x = 1\n", encoding="utf-8")


def edita(d, ruta="a.py", pedido=""):
    return llamar("edit_file", {"Path": str(d / ruta), "Target": "x = 1", "Replacement": "x = 2"}, pedido)


verifica("repo en main: editar bloqueado", edita(r_main), "deny", "git checkout -b nova/")
verifica("repo en main: escribir archivo NUEVO bloqueado", llamar("write_to_file", {
    "TargetFile": str(r_main / "nuevo.py"), "CodeContent": "a = 1\n"}), "deny", "rama")
verifica("repo en develop: bloqueado", edita(r_dev), "deny", "git checkout -b nova/")
verifica("repo en HEAD separado: bloqueado", edita(r_det), "deny", "git checkout -b nova/")
verifica("repo en nova/arreglo-login: permitido", edita(r_nova), "auto_approve")
verifica("repo en feature/login: permitido", edita(r_feat), "auto_approve")
verifica("carpeta sin git: permitido", edita(sin_git), "auto_approve")
verifica("ruta que no existe: no rompe (sin git)", llamar("write_to_file", {
    "TargetFile": str(sin_git / "no" / "existe" / "z.py"), "CodeContent": "a"}), "libre")
verifica("main pero el usuario pide trabajar en main", edita(r_main, pedido="trabaja en main directamente"), "auto_approve")

# ---------------------------------------------------------------- B2) git add / commit / push
def cmd(d, c, pedido="", conv=None):
    return llamar("run_command", {"CommandLine": c, "Cwd": str(d)}, pedido, conv)


verifica("git add en nova/x", cmd(r_nova, f'git -C "{r_nova}" add a.py'), "libre")
verifica("git commit en nova/x: sin pedir permiso", cmd(r_nova, f'git -C "{r_nova}" commit -m "paso 1"'), "auto_approve")
verifica("git add + commit encadenado en nova/x", cmd(r_nova, f'git add a.py; git commit -m "paso 2"'), "auto_approve")
verifica("git commit en main: pide permiso", cmd(r_main, f'git -C "{r_main}" commit -m "x"'), "force_ask", "nova/")
verifica("git commit en main con 'haz commit' del usuario", cmd(r_main, f'git -C "{r_main}" commit -m "x"', "haz commit"), "libre")
verifica("git add en main: no estorba", cmd(r_main, f'git -C "{r_main}" add a.py'), "libre")
r_push = repo("r_push", "nova/solo-notas")
(r_push / "notas.md").write_text("# notas\n", encoding="utf-8")
r_pmain = repo("r_pmain", "main")
(r_pmain / "notas.md").write_text("# notas\n", encoding="utf-8")
verifica("git push en nova/x: pide permiso", cmd(r_push, f'git -C "{r_push}" push origin nova/solo-notas'), "force_ask", "OK del usuario")
verifica("git push en main: pide permiso", cmd(r_pmain, f'git -C "{r_pmain}" push origin main'), "force_ask", "OK del usuario")
verifica("git push en nova/x con 'sube los cambios a GitHub'", cmd(r_push, f'git -C "{r_push}" push origin nova/solo-notas',
                                                                   "sube los cambios a GitHub"), "libre")
verifica("git merge en nova/x: pide permiso", cmd(r_nova, f'git -C "{r_nova}" merge main'), "force_ask", "OK del usuario")
verifica("git rebase en nova/x: pide permiso", cmd(r_nova, f'git -C "{r_nova}" rebase main'), "force_ask", "OK del usuario")
verifica("git reset --hard en nova/x: pide permiso", cmd(r_nova, f'git -C "{r_nova}" reset --hard HEAD~1'), "force_ask")
verifica("git push --force en nova/x: pide permiso", cmd(r_nova, f'git -C "{r_nova}" push --force origin nova/x'), "force_ask")
verifica("git branch -D en nova/x: pide permiso", cmd(r_nova, f'git -C "{r_nova}" branch -D nova/vieja'), "force_ask")
verifica("git checkout -b nova/otra: libre", cmd(r_main, f'git -C "{r_main}" checkout -b nova/otra'), "libre")
verifica("git status en main: libre", cmd(r_main, f'git -C "{r_main}" status'), "libre")
verifica("git commit sin repo: nada", cmd(sin_git, "git commit -m x"), "libre")
# el escaner de secretos sigue actuando en nova/x: commit con .env en el indice -> deny
(r_nova / ".env").write_text("API=1\n", encoding="utf-8")
git(r_nova, "add", "-f", ".env")
verifica("commit en nova/x con .env en el indice: sigue bloqueado", cmd(r_nova, f'git -C "{r_nova}" commit -m "x"'), "deny", "secretos")
git(r_nova, "rm", "-q", "--cached", ".env")

# ---------------------------------------------------------------- B3) aviso suave tras >8 ediciones sin commit
conv_av = f"{PREFIJO}-aviso"
r_av = repo("r_aviso", "nova/prueba-aviso")
avisos = []
for i in range(10):
    f = r_av / f"f{i}.py"
    f.write_text("x = 1\n", encoding="utf-8")
    s = llamar("edit_file", {"Path": str(f), "Target": "x = 1", "Replacement": "x = 2"}, conv=conv_av)
    avisos.append("commit" in s.get("reason", "").lower())
    if i == 8:
        verifica("aviso suave: 9a edicion sin commit avisa (no bloquea)", s, "auto_approve", "git commit")
verifica("aviso suave: las 8 primeras ediciones no avisan", {"decision": "auto_approve" if not any(avisos[:8]) else "MAL"},
         "auto_approve")
verifica("aviso suave: tras git commit se reinicia el contador", cmd(r_av, f'git -C "{r_av}" commit -m "paso"', conv=conv_av),
         "auto_approve")
s = llamar("edit_file", {"Path": str(r_av / "f0.py"), "Target": "x = 2", "Replacement": "x = 3"}, conv=conv_av)
verifica("aviso suave: despues del commit ya no avisa", {"decision": "auto_approve" if "commit" not in s.get("reason", "").lower() else "MAL"},
         "auto_approve")

print(f"{ok}/{total}")
try:  # limpieza: carpeta temporal y entradas de estado de esta prueba
    est = json.loads(ESTADO.read_text(encoding="utf-8"))
    est = {k: v for k, v in est.items() if PREFIJO not in k}
    ESTADO.write_text(json.dumps(est), encoding="utf-8")
except (OSError, ValueError):
    pass
shutil.rmtree(BASE, ignore_errors=True)
sys.exit(0 if ok == total else 1)
