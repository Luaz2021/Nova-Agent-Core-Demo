import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"  # 13/12: las pruebas no ensucian telemetria_hooks.jsonl
import json
import subprocess
import sys

from pathlib import Path as _P

# 29/11 noche (Claude): rutas sacadas del equipo (el Doctor avisaba "rutas escritas a fuego": en el PC fallaban)
HOOK = str(_P(__file__).resolve().with_name("nova_hook.py"))
T = str(_P.home() / ".gemini" / "antigravity" / "brain" / "9bbbeaff-7d28-4227-91b5-1046995643ef" / ".system_generated"
        / "logs" / "transcript.jsonl")
G = str(_P.home() / ".gemini")
P = r"g:\nube\cosas\zona_pruebas\prueba_diseño_nova_v1"
Z = r"g:\nube\cosas\zona_pruebas"
WS = [P]


def rc(c):
    return {"CommandLine": c, "Cwd": P}


casos = [
    ("leer fuera (letras.js de ASCUA)", "read_file", {"Path": Z + r"\cafe3_claude_top\js\letras.js"}, "auto_approve"),
    ("listar fuera (Get-ChildItem)", "run_command", rc(f'Get-ChildItem -Recurse "{Z}\\cafe3_claude_top" -Depth 2'), "auto_approve"),
    ("escribir fuera (otra web)", "write_to_file", {"TargetFile": Z + r"\cafe3_claude_top\js\x.js", "CodeContent": "a"}, "force_ask"),
    # 02/12 (Claude, T-31): limite de web por lineas y por caracteres (trampa de apretarla)
    ("web normal de 450 lineas", "write_to_file", {"TargetFile": P + r"\proceso\8_web\g.html", "CodeContent": "<p>hola</p>\n" * 450}, "deny"),
    ("web apretada: 40 lineas de 1.500 car.", "write_to_file", {"TargetFile": P + r"\proceso\8_web\a.html", "CodeContent": ("<div>" + "x" * 1495 + "\n") * 40}, "deny"),
    ("web pequena de 120 lineas", "write_to_file", {"TargetFile": P + r"\proceso\8_web\p.html", "CodeContent": "<p>linea normal de una web</p>\n" * 120}, "libre"),
    ("escribir dentro", "write_to_file", {"TargetFile": P + r"\proceso\8_web\nota.md", "CodeContent": "a"}, "auto_approve"),
    ("borrar SU archivo dentro del proyecto", "run_command", rc(f'Remove-Item "{P}\\proceso\\x.txt"'), "auto_approve"),
    ("borrar SU carpeta con python dentro", "run_command",
     rc(f'@\'\nimport shutil\nshutil.rmtree(r"{P}\\proceso\\9_revision\\v2_pc")\n\'@ | & $env:NOVA_PYTHON -'), "auto_approve"),
    ("borrar el proyecto entero", "run_command", rc(f'Remove-Item -Recurse "{P}"'), "force_ask"),
    ("borrar con comodin", "run_command", rc(f'Remove-Item "{P}\\*" -Recurse'), "force_ask"),
    ("borrar fuera (otra web)", "run_command", rc(f'Remove-Item "{Z}\\cafe3_claude_top\\index.html"'), "force_ask"),
    ("borrar en .gemini", "run_command", rc(f'Remove-Item "{G}\\antigravity\\scratch\\a.txt"'), "force_ask"),
    ("git reset en el proyecto", "run_command", rc(f'git -C "{P}" reset --hard'), "force_ask"),
    ("copiar informe dentro del proyecto (Drive->Drive)", "run_command",
     rc(f'Copy-Item "{P}\\proceso\\8_web\\diseno\\detector_ia.md" "{P}\\proceso\\9_revision\\detector_ia.md"'), "auto_approve"),
    ("copiar de su temporal (.gemini) al proyecto", "run_command",
     rc(f'Copy-Item "{G}\\antigravity\\temporal\\informe.md" "{P}\\proceso\\9_revision\\informe.md"'), "auto_approve"),
    ("copiar de Drive A .gemini (saltarse el sync)", "run_command",
     rc(f'Copy-Item "{Z}\\x.py" "{G}\\antigravity\\scripts\\x.py"'), "deny"),
    ("copiar desde el Antigravity de Drive", "run_command",
     rc(f'Copy-Item "G:\\Mi unidad\\Antigravity\\scripts\\x.py" "{P}\\x.py"'), "deny"),
]
# 29/11 noche (Claude): freno de proyectos de TRABAJO (AGENTS.md **Tipo:** trabajo). Repos de prueba al vuelo.
import tempfile
from pathlib import Path


def repo(tipo):
    d = Path(tempfile.mkdtemp(prefix=f"nova_{tipo}_"))
    subprocess.run(["git", "init", "-q", "-b", "feature/login", str(d)], check=True)
    if tipo == "trabajo":
        (d / "AGENTS.md").write_text("# X\n\n**Tipo:** trabajo\n**Rama asignada:** `feature/login`\n", encoding="utf-8")
    return str(d)


RT, RP = repo("trabajo"), repo("propio")
casos += [
    ("trabajo: push a main", "run_command", rc(f'git -C "{RT}" push origin main'), "deny"),
    ("trabajo: push a develop (refspec)", "run_command", rc(f'git -C "{RT}" push origin HEAD:develop'), "deny"),
    ("trabajo: push de rama nova/", "run_command", rc(f'git -C "{RT}" push origin nova/tarea-1'), "deny"),
    ("trabajo: push a otra rama", "run_command", rc(f'git -C "{RT}" push origin feature/otra'), "deny"),
    ("trabajo: push a la rama asignada", "run_command", rc(f'git -C "{RT}" push origin feature/login'), "no_deny"),
    ("trabajo: git push a secas (rama asignada)", "run_command", rc(f'git -C "{RT}" push'), "no_deny"),
    ("repo propio: push a main (sin reglas)", "run_command", rc(f'git -C "{RP}" push origin main'), "no_deny"),
    # revision PR #9: agujeros que habia
    ("trabajo: push --all", "run_command", rc(f'git -C "{RT}" push --all origin'), "deny"),
    ("trabajo: push --mirror", "run_command", rc(f'git -C "{RT}" push --mirror origin'), "deny"),
    ("trabajo: push --tags", "run_command", rc(f'git -C "{RT}" push --tags origin'), "deny"),
    ("trabajo: push --delete de su rama", "run_command", rc(f'git -C "{RT}" push origin --delete feature/login'), "deny"),
    ("trabajo: forzar con +rama", "run_command", rc(f'git -C "{RT}" push origin +feature/login'), "deny"),
    ("trabajo: cd al repo y push a main", "run_command", rc(f'cd "{RT}"; git push origin main'), "deny"),
    ("trabajo: -u origin rama asignada", "run_command", rc(f'git -C "{RT}" push -u origin feature/login'), "no_deny"),
]
# 02/12 (Claude, a pedido del usuario): puerta de auditoria antes de publicar + freno de paquetes inventados.
# "libre" = ni deny ni force_ask. El PAQUETE.md de prueba se crea en la ruta REAL de nova_seguridad.py y se borra al final.
from datetime import datetime

SEG = _P.home() / ".gemini" / "antigravity" / "documentos_generados" / "seguridad"


PIP = r".\.venv\Scripts\pip"
BASE_PUB = tempfile.mkdtemp(prefix="nova_pub_base_")
WS.append(BASE_PUB)  # dentro del workspace: si no, el modo charla pregunta antes y tapa la regla que se prueba


def repo_codigo(con_codigo):
    d = Path(tempfile.mkdtemp(prefix="nova_pub_", dir=BASE_PUB))
    subprocess.run(["git", "init", "-q", "-b", "main", str(d)], check=True)
    (d / ("package.json" if con_codigo else "notas.md")).write_text("{}" if con_codigo else "# notas", encoding="utf-8")
    return str(d)


RC, RS, RA = repo_codigo(True), repo_codigo(False), repo_codigo(True)
# 02/12 (Claude, a pedido del usuario): niveles de auditoria. RA = auditoria completa (nivel 2, sin pendientes);
# RPEN = VERIFICACION con [PENDIENTE]; RNIV = AGENTS.md pide nivel 4 y el paquete es de nivel 2; RSV = sin VERIFICACION.
RPEN, RNIV, RSV, RLEG = repo_codigo(True), repo_codigo(True), repo_codigo(True), repo_codigo(True)
(Path(RNIV) / "AGENTS.md").write_text("# X\n\n**Seguridad:** nivel 4\n", encoding="utf-8")
(Path(RLEG) / "AGENTS.md").write_text("# X\n\n**Seguridad:** nivel 1\n", encoding="utf-8")
AUDS = []


def auditoria(repo_dir, nivel, verificacion):
    d = SEG / f"{Path(repo_dir).name}_{datetime.now():%Y%m%d_%H%M}"
    d.mkdir(parents=True, exist_ok=True)
    cab = f"Nivel exigido: {nivel}\n" if nivel is not None else ""
    (d / "PAQUETE.md").write_text(f"# prueba\n\n{cab}", encoding="utf-8")
    if verificacion is not None:
        (d / "VERIFICACION.md").write_text(verificacion, encoding="utf-8")
    AUDS.append(d)
    return d


VER_OK = "# VERIFICACION\n\n- Secretos: [OK: gitleaks limpio]\n- XSS: [DESCARTADO: sin camino]\n"
VER_PEN = "# VERIFICACION\n\n- Secretos: [PENDIENTE]\n- XSS: [OK: x]\n- CORS: [PENDIENTE]\n"
auditoria(RA, 2, VER_OK)
auditoria(RPEN, 2, VER_PEN)
auditoria(RNIV, 2, VER_OK)
auditoria(RSV, 2, None)
auditoria(RLEG, None, VER_OK)  # antigua sin linea `Nivel exigido:` = nivel 1; el proyecto pide 1 -> vale
# 20/12 (Claude): desde la puerta de produccion, 'vercel deploy --prod' pide ademas un sello de checklist. RA lleva uno
# valido en una carpeta temporal (NOVA_PRODUCCION_SALIDA la heredan los hooks lanzados abajo) para que ese caso siga
# probando la auditoria y no la puerta (que ya prueba test_hook_produccion_puerta.py).
SALIDA_PROD = tempfile.mkdtemp(prefix="nova_prod_sello_")
_os_tp.environ["NOVA_PRODUCCION_SALIDA"] = SALIDA_PROD
(Path(SALIDA_PROD) / ".produccion_sello.json").write_text(json.dumps({
    "proyecto": str(Path(RA).resolve()), "tipos": ["web"], "ts": datetime.now().timestamp(),
    "fecha": datetime.now().isoformat(timespec="seconds"), "head": "", "items": {}, "resultado": "OK"}), encoding="utf-8")
casos += [
    ("publicar: push con auditoria + VERIFICACION sin pendientes", "run_command", rc(f'git -C "{RA}" push origin main'), "libre"),
    ("publicar: push con [PENDIENTE] en VERIFICACION", "run_command", rc(f'git -C "{RPEN}" push origin main'), "force_ask"),
    ("publicar: nivel insuficiente (AGENTS pide 4, paquete 2)", "run_command", rc(f'git -C "{RNIV}" push origin main'), "force_ask"),
    ("publicar: paquete sin VERIFICACION.md", "run_command", rc(f'git -C "{RSV}" push origin main'), "force_ask"),
    ("publicar: auditoria antigua sin nivel (=1) en proyecto de nivel 1", "run_command", rc(f'git -C "{RLEG}" push origin main'), "libre"),
    ("publicar: despliegue con [PENDIENTE]", "run_command", {"CommandLine": "vercel --prod", "Cwd": RPEN}, "force_ask"),
    ("publicar: push sin auditoria en repo con codigo", "run_command", rc(f'git -C "{RC}" push origin main'), "force_ask"),
    ("publicar: push con PAQUETE.md reciente", "run_command", rc(f'git -C "{RA}" push origin main'), "libre"),
    ("publicar: push en repo sin codigo", "run_command", rc(f'git -C "{RS}" push origin main'), "libre"),
    ("publicar: cd al repo y push sin auditoria", "run_command", rc(f'cd "{RC}"; git push'), "force_ask"),
    ("publicar: commit (no push) sin auditoria", "run_command", rc(f'git -C "{RC}" commit -m "arreglo del push"'), "libre"),
    ("publicar: vercel --prod sin auditoria", "run_command", {"CommandLine": "vercel --prod", "Cwd": RC}, "force_ask"),
    ("publicar: npm run deploy sin auditoria", "run_command", {"CommandLine": "npm run deploy", "Cwd": RC}, "force_ask"),
    ("no publica: npm run build", "run_command", {"CommandLine": "npm run build", "Cwd": RC}, "libre"),
    ("publicar: vercel deploy --prod con auditoria", "run_command", {"CommandLine": "vercel deploy --prod", "Cwd": RA}, "libre"),
    ("publicar: wrangler pages deploy sin auditoria", "run_command",
     {"CommandLine": "npx wrangler pages deploy dist", "Cwd": RS}, "force_ask"),
    ("paquetes: npm install express", "run_command", rc("npm install express"), "libre"),
    # pip va con el .venv del proyecto: sin el, otra regla (antigua) de este hook ya lo deniega por su cuenta
    ("paquetes: pip install requests==2.32.0", "run_command", rc(PIP + " install requests==2.32.0"), "libre"),
    ("paquetes: npm install nombre inexistente", "run_command", rc("npm install nova-paquete-que-no-existe-8213"), "deny"),
    ("paquetes: pip install nombre inexistente", "run_command", rc(PIP + " install nova-paquete-que-no-existe-8213"), "deny"),
    ("paquetes: pip install -r requirements.txt", "run_command", rc(PIP + " install -r requirements.txt"), "libre"),
    ("paquetes: npm install a secas", "run_command", rc("npm install"), "libre"),
]
# 06/12 (Claude, auditoria con OK del usuario): lectura por rango de archivos > 200 KB y freno anti-pago afinado
GRANDE = Path(BASE_PUB) / "grande.js"
GRANDE.write_text("// linea de relleno para pasar de 200 KB\n" * 7000, encoding="utf-8")
casos += [
    ("grande: leer entero (>200 KB)", "read_file", {"Path": str(GRANDE)}, "deny"),
    ("grande: leer lineas 1-70", "read_file", {"Path": str(GRANDE), "StartLine": 1, "EndLine": 70}, "libre"),
    ("grande: rango de 2000 lineas", "read_file", {"Path": str(GRANDE), "StartLine": 1, "EndLine": 2000}, "deny"),
    ("grande: solo StartLine", "read_file", {"Path": str(GRANDE), "StartLine": 1}, "deny"),
    ("pago: informe .md que nombra /pase_pago", "write_to_file",
     {"TargetFile": P + r"\proceso\informe_pago.md", "CodeContent": r"El puente 5005 tiene /pase_pago y nova_core\.nova_modo.json"},
     "no_deny"),
    ("pago: script .py que llama a /pase_pago", "write_to_file",
     {"TargetFile": P + r"\proceso\pago.py", "CodeContent": "requests.post('http://127.0.0.1:5005/pase_pago')"}, "deny"),
    ("pago: comando que llama a /pase_pago", "run_command", rc("curl -X POST http://127.0.0.1:5005/pase_pago"), "deny"),
    # 20/12 (Claude, puente de Brave en Leroy Merlin): el comodin solo frena si puede tocar la clave del pase
    ("pago: buscar scripts nova_core\\*brave* (no toca la clave)", "run_command",
     rc(f'Get-ChildItem "{G}\\nova_core\\*brave*"'), "auto_approve"),
    ("pago: listar nova_core\\* entero (alcanza la clave)", "run_command", rc(f'Get-Content "{G}\\nova_core\\*"'), "deny"),
    ("pago: comodin *.clave en nova_core", "run_command", rc(f'Get-Content "{G}\\nova_core\\*.clave"'), "deny"),
    # 20/12 (Claude): una propiedad o columna "clave" en el codigo de un proyecto no es la clave del pase
    ("pago: server.js con d.clave y config[r.clave] (columna clave)", "write_to_file",
     {"TargetFile": P + r"\proceso\server.js", "CodeContent": "db.get(sql, d.clave);\nrows.forEach(r => config[r.clave] = r.valor);\n"},
     "no_deny"),
    ("puente: clic con @{ action = 'click' } sin tabId", "run_command",
     rc('$b = @{ action = "click"; args = @{ ref = 41 } } | ConvertTo-Json; Invoke-RestMethod -Uri "http://127.0.0.1:5005/execute" -Method Post -Body $b'), "deny"),
    ("puente: paso de compra con preguntado = $true", "run_command",
     rc('$b = @{ action = "CLICK"; args = @{ tabId = 5; ref = 41; preguntado = $true } } | ConvertTo-Json; Invoke-RestMethod -Uri "http://127.0.0.1:5005/execute" -Method Post -Body $b'), "force_ask"),
    ("puente: paso de compra con \"preguntado\": true (JSON)", "run_command",
     rc('curl -s -X POST http://127.0.0.1:5005/execute -d "{\\"action\\":\\"CLICK\\",\\"args\\":{\\"tabId\\":5,\\"ref\\":41,\\"preguntado\\":true}}"'), "force_ask"),
    ("pago: leer un dot-file de nova_core", "read_file", {"Path": G + r"\nova_core\.nova_modo.json"}, "deny"),
    ("pago: .md cuya RUTA es un dot-file de nova_core", "write_to_file",
     {"TargetFile": G + r"\nova_core\.notas.md", "CodeContent": "hola"}, "deny"),
]
# 08/12 (T-89): trabajo vivo en Drive. Escribir en el scratch de Drive (ruta de nova_rutas) pasa como en el local;
# el local viejo sigue valiendo (equipo sin migrar). Sin Drive, nova_rutas devuelve el local y los dos casos coinciden.
sys.path.insert(0, str(_P.home() / ".gemini" / "antigravity" / "scripts"))
import nova_rutas as _nr
SC_DRIVE = str(_nr.scratch_dir(crear=False))
SC_LOCAL = str(_P.home() / ".gemini" / "antigravity" / "scratch")
casos += [
    ("trabajo Drive: escribir en scratch de Drive", "write_to_file",
     {"TargetFile": SC_DRIVE + r"\20261208_prueba\nota.md", "CodeContent": "a"}, "auto_approve"),
    ("trabajo Drive: escribir en scratch local viejo", "write_to_file",
     {"TargetFile": SC_LOCAL + r"\20261208_prueba\nota.md", "CodeContent": "a"}, "auto_approve"),
    ("trabajo Drive: documento Word en scratch de Drive (en charla: a documentos)", "write_to_file",
     {"TargetFile": SC_DRIVE + r"\20261208_prueba\informe.docx", "CodeContent": "a"}, "deny"),
    ("trabajo Drive: documento Word en scratch local viejo (en charla: a documentos)", "write_to_file",
     {"TargetFile": SC_LOCAL + r"\20261208_prueba\informe.docx", "CodeContent": "a"}, "deny"),
]
# 08/12 (T-89, pasos 6-7): memoria viva y temporal tambien viven en nova_trabajo (nova_rutas). Leerlas y copiar un
# adjunto de temporal al proyecto pasa como con las carpetas locales; sin Drive coinciden con las locales.
MEM_DRIVE = str(_nr.memoria_viva_dir(crear=False))
TMP_DRIVE = str(_nr.temporal_dir(crear=False))
TMP_LOCAL = str(_P.home() / ".gemini" / "antigravity" / "temporal")
casos += [
    ("memoria viva: leer el puente (Drive o local)", "read_file", {"Path": MEM_DRIVE + r"\ultimo_contexto_puente.md"}, "auto_approve"),
    ("memoria viva: leer un chat_log con Get-Content", "run_command",
     rc(f'Get-Content "{MEM_DRIVE}\\chat_logs\\chat_1.txt" -Tail 20'), "auto_approve"),
    ("temporal Drive: leer un adjunto", "read_file", {"Path": TMP_DRIVE + r"\2026-12\adjunto.md"}, "auto_approve"),
    ("temporal Drive: copiar un adjunto al proyecto", "run_command",
     rc(f'Copy-Item "{TMP_DRIVE}\\informe.md" "{P}\\proceso\\9_revision\\informe.md"'), "auto_approve"),
    ("temporal local viejo: copiar un adjunto al proyecto", "run_command",
     rc(f'Copy-Item "{TMP_LOCAL}\\informe.md" "{P}\\proceso\\9_revision\\informe.md"'), "auto_approve"),
]
# 23/12: la auditoria del director (0 tokens) no pide clic; con otra orden detras, si
DIR = f'& $env:NOVA_PYTHON "{G}\\antigravity\\herramientas\\director\\nova_director.py" auditoria "{Z}\\otra_app"'
casos += [("director: auditoria de un proyecto", "run_command", rc(DIR), "auto_approve")]
casos += [(f"director: auditoria encadenada con {s}", "run_command", rc(f'{DIR} {s} Remove-Item "{Z}\\otra_app\\a.txt"'),
           "force_ask") for s in (";", "|", "&")]
for _v in ("resumen", "auditoria"):
    _b, _rm = DIR.replace(" auditoria ", f" {_v} "), f'Remove-Item "{Z}\\otra_app\\a.txt"'
    casos += [(f"director: {_v} normal", "run_command", rc(_b), "auto_approve")]
    casos += [(f"director: {_v} con otra orden en {n}", "run_command", rc(_b + x), "force_ask") for n, x in (
        ("salto de linea", "\n" + _rm), ("retorno de carro", "\r" + _rm), ("$()", f" $({_rm})"), ("@()", f" @({_rm})"),
        ("()", f" ({_rm})"))]
    casos += [(f"director: {_v} con redireccion {r}", "run_command", rc(f'{_b} {r}'), "force_ask") for r in (
        f'> "{Z}\\a.txt"', f'>>"{Z}\\a.txt"', f'2> "{Z}\\a.txt"', f'*> "{Z}\\a.txt"')]
casos += [("director: lanzar con > entre comillas", "run_command",
           rc(DIR.replace(" auditoria ", " lanzar ") + ' --idea "notas > 5"'), "auto_approve")]
ok = 0
# 04/12 (Claude): push/commit fuera de nova/* piden OK del usuario (regla_git_ramas). Estos casos prueban la PUERTA DE
# AUDITORIA, no el permiso: simulan que el usuario pidio subir/commitear en su mensaje.
PEDIDOS = {n: "sube los cambios a GitHub" for n in (
    "publicar: push con auditoria + VERIFICACION sin pendientes",
    "publicar: auditoria antigua sin nivel (=1) en proyecto de nivel 1",
    "publicar: push con PAQUETE.md reciente",
    "publicar: push en repo sin codigo")}
PEDIDOS["publicar: commit (no push) sin auditoria"] = "haz commit de los cambios"
# 20/12 (Claude): estos casos prueban permisos, no las LECTURAS OBLIGATORIAS (que tienen su test): la conversacion de
# prueba ya ha leido todas las guias (si no, p. ej. 'vercel deploy' frena pidiendo la skill proveedores-cloud).
import nova_lecturas as _NL  # noqa: E402
for _g in _NL._todas_las_guias(_NL.cargar_config()).values():
    _NL.registrar_lectura("prueba00-claude-hook-0000", "view_file", {"AbsolutePath": str(_g), "StartLine": 1, "EndLine": 100000})
for nombre_caso, tool, args, quiero in casos:
    d = {"toolCall": {"name": tool, "args": args}, "transcriptPath": T, "conversationId": "prueba00-claude-hook-0000", "workspacePaths": WS,
         # 05/12: "sin estudio" = estos casos prueban permisos, no el freno del estudio de diseno (que frena una vez)
         "lastUserInput": PEDIDOS.get(nombre_caso, "sin estudio")}
    r = subprocess.run([sys.executable, HOOK], input=json.dumps(d).encode(), capture_output=True, timeout=60)
    try:
        salida = json.loads(r.stdout.decode("utf-8"))
        dec = salida["decision"]
    except Exception as ex:  # noqa: BLE001
        salida, dec = {}, f"SALIDA INVALIDA: {ex}"
    if quiero == "no_deny":
        bien = dec != "deny" and not dec.startswith("SALIDA")
    elif quiero == "libre":
        bien = dec not in ("deny", "force_ask") and not dec.startswith("SALIDA")
    else:
        bien = dec == quiero
    ok += bien
    print(("OK " if bien else "MAL"), nombre_caso, "->", dec)
    if nombre_caso.startswith(("publicar", "paquetes")) and not bien:
        print("    salida:", str(salida)[:300])
print(f"{ok}/{len(casos)}")
import shutil
for _a in AUDS:
    shutil.rmtree(_a, ignore_errors=True)
for _d in (RT, RP, RC, RS, RA, BASE_PUB, SALIDA_PROD):
    shutil.rmtree(_d, ignore_errors=True)
