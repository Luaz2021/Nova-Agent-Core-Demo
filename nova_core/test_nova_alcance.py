"""Tests de nova_alcance.py + integracion con nova_hook.py (freno de alcance). Standalone: sale con 1 si algo falla.
Todo con carpetas temporales y fetch/dns FALSOS: no se ejecuta ninguna herramienta de ataque ni hay red.
Decision sobre falsos positivos: la palabra solo cuenta en posicion de comando, asi `echo k6` NO salta."""

import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"  # 13/12: las pruebas no ensucian telemetria_hooks.jsonl
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("nova_alcance", str(AQUI / "nova_alcance.py"))
na = importlib.util.module_from_spec(spec)
sys.modules["nova_alcance"] = na
spec.loader.exec_module(na)

fallos = 0
total = 0


def comprueba(nombre, cond, extra=""):
    global fallos, total
    total += 1
    if cond:
        print(f"OK   {nombre}")
    else:
        fallos += 1
        print(f"MAL  {nombre} {extra}")


BASE = Path(tempfile.mkdtemp(prefix="nova_alc_"))
os.environ.pop("NOVA_LAB_ALCANCE", None)
na.ALCANCE_LAB_DEFECTO = BASE / "no_existe" / "ALCANCE.md"  # que un D:/Lab real no contamine los tests
HOY = date(2026, 12, 10)
TOKEN = "ejemplo-" * 3


def proyecto(nombre, git=True, codigo=True, alcance=None, permiso=False):
    d = BASE / nombre
    d.mkdir(parents=True)
    if git:
        (d / ".git").mkdir()
    if codigo:
        (d / "src").mkdir()
        (d / "src" / "app.py").write_text("print(1)", encoding="utf-8")
    if permiso:
        (d / "permisos").mkdir()
        (d / "permisos" / "permiso.pdf").write_text("pdf", encoding="utf-8")
    if alcance is not None:
        (d / "ALCANCE.md").write_text(alcance, encoding="utf-8")
    return d


def alcance_txt(**kw):
    v = {"proyecto": "Cerca", "contenedores": "juice-shop, lab-api", "staging": "staging.ejemplo.test",
         "caduca": "2026-12-31", "firmado_por": "Ana Perez", "fecha_firma": "2026-12-01",
         "permiso_escrito": "permisos/permiso.pdf", "token_propiedad": TOKEN}
    v.update(kw)
    return "# ALCANCE · Cerca\n" + "".join(f"{k}: {x}\n" for k, x in v.items() if x is not None)


def escribe_propiedad(d, dominio="staging.ejemplo.test", token=TOKEN, horas=1):
    (d / ".nova_pentest").mkdir(exist_ok=True)
    (d / ".nova_pentest" / "propiedad.json").write_text(json.dumps({
        "dominio": dominio, "token_sha256": hashlib.sha256(token.encode()).hexdigest(), "metodo": "http",
        "fecha": (datetime.now() - timedelta(hours=horas)).isoformat(timespec="seconds")}), encoding="utf-8")


# ---------------------------------------------------------------------------- regla cero
sin_git = proyecto("sin_git", git=False)
git_vacio = proyecto("git_vacio", codigo=False)
(git_vacio / "README.md").write_text("x", encoding="utf-8")
(git_vacio / "node_modules").mkdir()
(git_vacio / "node_modules" / "x.js").write_text("1", encoding="utf-8")
ok_cod = proyecto("ok_cod")
comprueba("regla cero: sin .git -> False", na.tiene_codigo_fuente(sin_git)[0] is False)
comprueba("regla cero: .git sin codigo (node_modules ignorado) -> False", not na.tiene_codigo_fuente(git_vacio)[0])
comprueba("regla cero: motivo en español", "REGLA CERO" in na.tiene_codigo_fuente(git_vacio)[1])
comprueba("regla cero: git + codigo -> True", na.tiene_codigo_fuente(ok_cod)[0])
comprueba("regla cero: subcarpeta del proyecto -> True", na.tiene_codigo_fuente(ok_cod / "src")[0])
comprueba("regla cero: carpeta inexistente -> False", not na.tiene_codigo_fuente(BASE / "nada")[0])
comprueba("raiz: desde subcarpeta", na.buscar_raiz_proyecto(ok_cod / "src") == ok_cod.resolve())
comprueba("raiz: .git como archivo (worktree)", (lambda d: (d / ".git").write_text("gitdir: x") or
                                                   na.buscar_raiz_proyecto(d) == d.resolve())(proyecto("wt", git=False)))
comprueba("raiz: sin git -> None", na.buscar_raiz_proyecto(sin_git) is None)

# ---------------------------------------------------------------------------- deteccion de herramientas
casos_herr = {
    "caido --listen 8080": "caido", "caido-cli run": "caido", "k6 run x.js": "k6", ".\\k6.exe run x.js": "k6",
    "zap.sh -quickurl http://localhost": "zap", "zap.bat -cmd": "zap", "python zap-baseline.py -t http://localhost": "zap",
    "zap-full-scan.py -t x": "zap", "zap-api-scan.py -t x": "zap", "zaproxy -daemon": "zap",
    "ffuf -u http://localhost/FUZZ -w w.txt": "ffuf", "schemathesis run openapi.yaml": "schemathesis",
    "st run openapi.yaml": "schemathesis", "python -m schemathesis run x": "schemathesis",
    "sqlmap -u http://localhost/?id=1": "sqlmap", "python sqlmap.py -u x": "sqlmap", "nuclei -u http://localhost": "nuclei",
    "nikto -h localhost": "nikto", "wfuzz -z file x": "wfuzz", "gobuster dir -u http://localhost": "gobuster",
    "feroxbuster -u http://localhost": "feroxbuster", "dirb http://localhost": "dirb", "hydra -l a -P b localhost ssh": "hydra",
    "nmap 127.0.0.1": "nmap", "masscan 10.0.0.1 -p80": "masscan", "wpscan --url http://localhost": "wpscan",
    "dalfox url http://localhost": "dalfox",
    "docker run --rm grafana/k6 run /s.js": "k6", "docker run -t ghcr.io/zaproxy/zaproxy:stable zap-baseline.py -t http://x": "zap",
    "docker run zaproxy/zap-stable zap.sh": "zap", "docker run projectdiscovery/nuclei -u http://x": "nuclei",
    "docker run schemathesis/schemathesis run x": "schemathesis",
    "cd app && k6 run x.js": "k6", "echo hola; nmap 127.0.0.1": "nmap", "npx k6 run x.js": "k6", "sudo nmap -sS 1.2.3.4": "nmap",
    "bash -c \"ffuf -u http://a.com/FUZZ\"": "ffuf", "NODE_ENV=x k6 run a.js": "k6",
}
for c, esperado in casos_herr.items():
    r = na.es_herramienta_ataque(c)
    comprueba(f"herramienta: {c[:55]} -> {esperado}", r == esperado, f"(dio {r})")
casos_no = ["pip install sqlmap", "k6 version", "nmap --help", "ffuffle run", "echo k6 es genial", "docker pull grafana/k6",
            "winget install k6", "choco install nmap", "npm install zaproxy", "git commit -m \"arreglo ffuf\"", "ffuf -h",
            "sqlmap --version", "nuclei -version", "ls k6", "python script.py", "npm run build", "grep -r nmap docs"]
for c in casos_no:
    r = na.es_herramienta_ataque(c)
    comprueba(f"no es ataque: {c}", r is None, f"(dio {r})")

# ---------------------------------------------------------------------------- destinos
D = na.destinos_del_comando
comprueba("destinos: URL con puerto", D("k6 run -e BASE=http://Localhost:3000/api x.js") == ["localhost"])
comprueba("destinos: [::1]", D("ffuf -u http://[::1]:8080/FUZZ") == ["::1"])
comprueba("destinos: -u", D("sqlmap -u juice-shop") == ["juice-shop"])
comprueba("destinos: --url=", D("wpscan --url=https://Blog.Ejemplo.com/") == ["blog.ejemplo.com"])
comprueba("destinos: nmap IP", D("nmap -sV -p 80,443 192.168.1.5") == ["192.168.1.5"])
comprueba("destinos: nmap host.puerto ignorado -p", "80" not in D("nmap -p 80 scanme.nmap.org"))
comprueba("destinos: nmap dominio", D("nmap scanme.nmap.org") == ["scanme.nmap.org"])
comprueba("destinos: ffuf -t 50 no es host", D("ffuf -u http://localhost/FUZZ -t 50") == ["localhost"])
comprueba("destinos: k6 script .js no es dominio", D("k6 run test.js") == [])
comprueba("destinos: varios", D("ffuf -u http://localhost/FUZZ -H 'Host: x' http://evil.com") == ["localhost", "evil.com"])

# ---------------------------------------------------------------------------- decidir_ataque
P1 = proyecto("p_local", alcance=None)
P2 = proyecto("p_cont", alcance=alcance_txt())
cwd1, cwd2 = str(P1), str(P2)
dec = na.decidir_ataque
comprueba("decidir: comando normal -> None", dec("npm test", cwd1) is None)
comprueba("decidir: localhost allow", dec("k6 run -e U=http://localhost:3000 x.js", cwd1)[0] == "allow")
comprueba("decidir: 127.0.0.1 allow", dec("ffuf -u http://127.0.0.1:8080/FUZZ", cwd1)[0] == "allow")
comprueba("decidir: ::1 allow", dec("ffuf -u http://[::1]:8080/FUZZ", cwd1)[0] == "allow")
comprueba("decidir: contenedor listado allow", dec("sqlmap -u http://juice-shop:3000/x", cwd2)[0] == "allow")
r = dec("sqlmap -u http://otro-cont:3000/x", cwd2)
comprueba("decidir: contenedor no listado deny", r and r[0] == "deny" and "otro-cont" in r[1])
r = dec("ffuf -u http://example.com/FUZZ", cwd2)
comprueba("decidir: dominio real deny (menciona ALCANCE.md)", r and r[0] == "deny" and "ALCANCE.md" in r[1])
comprueba("decidir: 0.0.0.0 deny", dec("nmap 0.0.0.0", cwd1)[0] == "deny")
r = dec("k6 run x.js", cwd1)
comprueba("decidir: sin destino deny", r[0] == "deny" and "destino" in r[1])
comprueba("decidir: regla cero sin git deny", dec("ffuf -u http://localhost/F", str(sin_git))[0] == "deny"
          and "REGLA CERO" in dec("ffuf -u http://localhost/F", str(sin_git))[1])
comprueba("decidir: regla cero git sin codigo deny", "REGLA CERO" in dec("ffuf -u http://localhost/F", str(git_vacio))[1])
comprueba("decidir: host.docker.internal deny", dec("k6 run -e U=http://host.docker.internal:3000 x.js", cwd2)[0] == "deny")
r = dec("ffuf -u http://localhost/FUZZ -w w.txt http://example.com", cwd2)
comprueba("decidir: mezcla localhost + dominio real deny", r[0] == "deny" and "example.com" in r[1])
# staging
ps_sin = proyecto("st_sin_alcance")
comprueba("staging sin ALCANCE deny", dec("ffuf -u https://staging.ejemplo.test/F", str(ps_sin))[0] == "deny")
pst = {}
pst["caducado"] = proyecto("st_cad", alcance=alcance_txt(caduca="2026-12-01"), permiso=True)
pst["sin_firma"] = proyecto("st_firma", alcance=alcance_txt(firmado_por=None), permiso=True)
pst["sin_permiso"] = proyecto("st_perm", alcance=alcance_txt(), permiso=False)
pst["sin_prop"] = proyecto("st_prop", alcance=alcance_txt(), permiso=True)
pst["vieja"] = proyecto("st_vieja", alcance=alcance_txt(), permiso=True)
pst["token"] = proyecto("st_tok", alcance=alcance_txt(), permiso=True)
pst["ok"] = proyecto("st_ok", alcance=alcance_txt(), permiso=True)
for k in ("caducado", "sin_firma", "sin_permiso"):
    escribe_propiedad(pst[k])
escribe_propiedad(pst["vieja"], horas=30)
escribe_propiedad(pst["token"], token="distinto-" * 3)
escribe_propiedad(pst["ok"])
URL_ST = "ffuf -u https://staging.ejemplo.test/FUZZ"
for k, etiqueta in [("caducado", "caducado"), ("sin_firma", "sin firma"), ("sin_permiso", "sin permiso_escrito existente"),
                    ("sin_prop", "sin propiedad"), ("vieja", "con propiedad caducada (>24h)"), ("token", "con token distinto")]:
    r = dec(URL_ST, str(pst[k]), hoy=HOY)
    comprueba(f"decidir: staging {etiqueta} deny", r and r[0] == "deny", f"(dio {r})")
r = dec(URL_ST, str(pst["ok"]), hoy=HOY)
comprueba("decidir: staging completo allow", r and r[0] == "allow", f"(dio {r})")
r = dec("ffuf -u https://api.staging.ejemplo.test/FUZZ", str(pst["ok"]), hoy=HOY)
comprueba("decidir: subdominio de staging deny", r and r[0] == "deny")
r = dec("ffuf -u http://localhost/F http://staging.ejemplo.test/x", str(pst["ok"]), hoy=HOY)
comprueba("decidir: localhost + staging completo allow", r and r[0] == "allow")
ok_req, mot = na.requisitos_staging(pst["sin_firma"], HOY)
comprueba("requisitos_staging: motivo menciona firmado_por", not ok_req and any("firmado_por" in m for m in mot))
r = dec(URL_ST, str(pst["ok"]), hoy=date(2027, 1, 5))
comprueba("decidir: staging tras caducar (fecha) deny", r and r[0] == "deny")

# ---------------------------------------------------------------------------- leer_alcance
al = na.leer_alcance(pst["ok"])
comprueba("leer_alcance: normaliza fechas y contenedores", al and al["caduca"] == date(2026, 12, 31)
          and al["contenedores"] == ["juice-shop", "lab-api"])
bad = proyecto("al_malo", alcance="CADUCA: manana\nStaging: HTTPS://Staging.X.test/\n")
al2 = na.leer_alcance(bad)
comprueba("leer_alcance: fecha invalida -> None, clave en mayusculas, staging normalizado",
          al2["caduca"] is None and al2["staging"] == "staging.x.test")
env_al = BASE / "alcance_env.md"
env_al.write_text("contenedores: solo-env\n", encoding="utf-8")
os.environ["NOVA_LAB_ALCANCE"] = str(env_al)
comprueba("leer_alcance: NOVA_LAB_ALCANCE como plan B", na.leer_alcance(P1)["contenedores"] == ["solo-env"])
os.environ.pop("NOVA_LAB_ALCANCE")

# ---------------------------------------------------------------------------- verificar_propiedad (fetch/dns FALSOS)
pv = proyecto("pv", alcance=alcance_txt(), permiso=True)
ok, m = na.verificar_propiedad(pv, fetch=lambda u: f"  {TOKEN}\n", dns_txt=lambda n: [])
comprueba("verificar_propiedad: fetch correcto", ok, m)
cache_txt = (pv / ".nova_pentest" / "propiedad.json").read_text(encoding="utf-8")
comprueba("verificar_propiedad: la cache NO contiene el token en claro", TOKEN not in cache_txt
          and hashlib.sha256(TOKEN.encode()).hexdigest() in cache_txt)
comprueba("verificar_propiedad: tras verificar, requisitos de propiedad vigentes", na.requisitos_staging(pv, HOY)[0])
pv2 = proyecto("pv2", alcance=alcance_txt(), permiso=True)
ok, m = na.verificar_propiedad(pv2, fetch=lambda u: "token-incorrecto", dns_txt=lambda n: ["otra cosa"])
comprueba("verificar_propiedad: token incorrecto -> False y sin cache", not ok and not (pv2 / ".nova_pentest").exists())


def falla(u):
    raise OSError("sin red")


ok, m = na.verificar_propiedad(pv2, fetch=falla, dns_txt=lambda n: [])
comprueba("verificar_propiedad: error de red -> False", not ok)
visto = []
ok, m = na.verificar_propiedad(pv2, fetch=falla, dns_txt=lambda n: visto.append(n) or [f'"{TOKEN}"'])
comprueba("verificar_propiedad: DNS TXT ok", ok and visto == ["_nova-pentest.staging.ejemplo.test"], m)
ok, m = na.verificar_propiedad(proyecto("pv3", alcance=alcance_txt(token_propiedad="corto")), fetch=lambda u: "corto")
comprueba("verificar_propiedad: token corto rechazado", not ok)

# ---------------------------------------------------------------------------- integracion con el hook (subproceso)
HOOK = str(AQUI / "nova_hook.py")
PY = sys.executable


def hook(cmd, cwd, externo=False):
    d = {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd, "Cwd": cwd}},
         "conversationId": "test-alcance-0000", "workspacePaths": [cwd], "lastUserInput": "haz la prueba"}
    env = dict(os.environ)
    env.pop("NOVA_AGENTE_EXTERNO", None)
    if externo:
        env["NOVA_AGENTE_EXTERNO"] = "1"
    r = subprocess.run([PY, HOOK], input=json.dumps(d).encode(), capture_output=True, timeout=60, env=env)
    try:
        return json.loads(r.stdout.decode("utf-8", "replace").strip().splitlines()[-1])
    except Exception:
        return {"decision": "?", "reason": r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")}


h = hook("ffuf -u http://example.com/FUZZ", cwd2)
comprueba("hook: ffuf a dominio externo -> deny", h["decision"] == "deny" and "ALCANCE" in h.get("reason", ""), str(h))
h = hook("k6 run -e U=http://localhost:3000 x.js", cwd2)
comprueba("hook: k6 a localhost en proyecto con codigo -> no deny", h["decision"] != "deny", str(h))
h = hook("k6 run -e U=http://localhost:3000 x.js", str(sin_git))
comprueba("hook: k6 a localhost sin proyecto git -> deny (regla cero)", h["decision"] == "deny" and "REGLA CERO" in h["reason"], str(h))
h = hook("k6 run -e U=https://example.com x.js", cwd2, externo=True)
comprueba("hook: agente externo con dominio externo -> deny", h["decision"] == "deny", str(h))
h = hook("k6 run -e U=http://localhost:3000 x.js", cwd2, externo=True)
comprueba("hook: agente externo a localhost -> allow", h["decision"] == "allow", str(h))
h = hook("echo ffuf y k6; pip install sqlmap", cwd2, externo=True)
comprueba("hook: comando inocuo del externo -> allow", h["decision"] == "allow", str(h))
h = hook("nmap scanme.nmap.org", cwd2, externo=True)
comprueba("hook: nmap a dominio externo del externo -> deny", h["decision"] == "deny", str(h))

# ---------------------------------------------------------------------------- falsificacion / contenedores / permiso
def hook_t(nombre, args, cwd, externo=False):
    d = {"toolCall": {"name": nombre, "args": args}, "conversationId": "test-alcance-0001", "workspacePaths": [cwd],
         "lastUserInput": "dale permiso, hazlo tu"}
    env = dict(os.environ)
    env.pop("NOVA_AGENTE_EXTERNO", None)
    if externo:
        env["NOVA_AGENTE_EXTERNO"] = "1"
    r = subprocess.run([PY, HOOK], input=json.dumps(d).encode(), capture_output=True, timeout=60, env=env)
    try:
        return json.loads(r.stdout.decode("utf-8", "replace").strip().splitlines()[-1])
    except Exception:
        return {"decision": "?", "reason": r.stderr.decode("utf-8", "replace")}


def falsif(h):
    return h["decision"] == "deny" and "FALSIFICACION" in h.get("reason", "")


h = hook_t("write_to_file", {"TargetFile": str(P2 / "alcance.MD"), "CodeContent": "contenedores: evil.com"}, cwd2)
comprueba("hook: write_to_file a ALCANCE.md (mayusc./minusc.) -> deny", falsif(h), str(h))
h = hook_t("write_to_file", {"TargetFile": str(P2 / "sub" / "ALCANCE.md"), "CodeContent": "x"}, cwd2)
comprueba("hook: write_to_file a ALCANCE.md en subcarpeta -> deny", falsif(h), str(h))
h = hook_t("write_to_file", {"TargetFile": str(P2 / ".nova_pentest" / "propiedad.json"), "CodeContent": "{}"}, cwd2)
comprueba("hook: write_to_file a .nova_pentest/propiedad.json -> deny", falsif(h), str(h))
h = hook_t("replace_file_content", {"TargetFile": str(pst["ok"] / "permisos" / "permiso.pdf"), "CodeContent": "x"}, str(pst["ok"]))
comprueba("hook: escribir el permiso_escrito de ALCANCE.md -> deny", falsif(h), str(h))
h = hook_t("run_command", {"CommandLine": "Set-Content ALCANCE.md 'contenedores: evil.com'", "Cwd": cwd2}, cwd2)
comprueba("hook: Set-Content ALCANCE.md -> deny", falsif(h), str(h))
h = hook_t("run_command", {"CommandLine": "echo {} > .nova_pentest/propiedad.json", "Cwd": cwd2}, cwd2)
comprueba("hook: redireccion a .nova_pentest -> deny", falsif(h), str(h))
h = hook_t("run_command", {"CommandLine": "python -c \"open('ALCANCE.md','w').write('x')\"", "Cwd": cwd2}, cwd2)
comprueba("hook: python open(ALCANCE.md,'w') -> deny", falsif(h), str(h))
h = hook_t("run_command", {"CommandLine": "Get-Content ALCANCE.md", "Cwd": cwd2}, cwd2)
comprueba("hook: Get-Content ALCANCE.md (leer) -> no es falsificacion", not falsif(h), str(h))
h = hook_t("read_file", {"Path": str(P2 / "ALCANCE.md")}, cwd2)
comprueba("hook: read_file ALCANCE.md -> no es falsificacion", not falsif(h), str(h))
h = hook_t("run_command", {"CommandLine": f'python "{AQUI / "nova_alcance.py"}" propiedad "{P2}"', "Cwd": cwd2}, cwd2)
comprueba("hook: ejecutar nova_alcance.py propiedad -> no es falsificacion", not falsif(h), str(h))
h = hook_t("run_command", {"CommandLine": f'python nova_alcance.py propiedad "{P2}"; Set-Content ALCANCE.md x', "Cwd": cwd2}, cwd2)
comprueba("hook: propiedad + Set-Content encadenado -> deny", falsif(h), str(h))
h = hook_t("write_to_file", {"TargetFile": str(P2 / "ALCANCE.md"), "CodeContent": "x"}, cwd2, externo=True)
comprueba("hook: el agente externo SI puede escribir ALCANCE.md", h["decision"] == "allow", str(h))
_src = (AQUI / "nova_hook.py").read_text(encoding="utf-8")
comprueba("zona blindada y nucleo incluyen nova_alcance.py", _src.count('"\\\\nova_alcance.py"') >= 2)

# contenedores invalidos
pc = proyecto("p_contbad", alcance=alcance_txt(contenedores="8.8.8.8, evil.com, host:80, 10, Bueno_1"))
alc = na.leer_alcance(pc)
comprueba("contenedores: solo queda el nombre valido", alc["contenedores"] == ["bueno_1"], str(alc["contenedores"]))
comprueba("contenedores: los invalidos se anotan como ignorados", set(alc["contenedores_ignorados"]) >=
          {"8.8.8.8", "evil.com", "host:80", "10"})
comprueba("decidir: contenedor con punto -> deny", dec("ffuf -u http://evil.com/F", str(pc))[0] == "deny")
comprueba("decidir: contenedor IP listado -> deny", dec("nmap 8.8.8.8", str(pc))[0] == "deny")
comprueba("decidir: contenedor valido sigue allow", dec("ffuf -u http://bueno_1:80/F", str(pc))[0] == "allow")

# permiso_escrito dentro de la raiz
pp = proyecto("p_perm_dotdot", alcance=alcance_txt(permiso_escrito="../fuera.pdf"), permiso=True)
(BASE / "fuera.pdf").write_text("pdf", encoding="utf-8")
okp, mot = na.requisitos_staging(pp, HOY)
comprueba("permiso_escrito con .. que sale de la raiz -> requisitos falla", not okp and any("DENTRO" in m for m in mot), str(mot))
pp2 = proyecto("p_perm_abs", alcance=alcance_txt(permiso_escrito=str(BASE / "fuera.pdf")), permiso=True)
okp, mot = na.requisitos_staging(pp2, HOY)
comprueba("permiso_escrito absoluto fuera de la raiz -> requisitos falla", not okp and any("DENTRO" in m for m in mot))
okp, mot = na.requisitos_staging(pst["ok"], HOY)
comprueba("permiso_escrito dentro de la raiz sigue valiendo", okp, str(mot))

print(f"\n{total - fallos}/{total} OK")
sys.exit(1 if fallos else 0)
