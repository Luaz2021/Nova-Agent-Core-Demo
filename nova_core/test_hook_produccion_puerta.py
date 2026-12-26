"""16/12 (Claude, kit de produccion): pruebas de la PUERTA DE PRODUCCION.
 - Stop: nova_hook_turno.revisar_produccion (dentro de stop()) y _afirma_produccion.
 - PreToolUse: nova_hook.puerta_produccion y su cableado en regla_contenido (force_ask).
nova_produccion.sello_valido se sustituye por un modulo falso (dict {raiz_normalizada: (bool, motivo)}): aqui no se prueba el
checklist sino la puerta. Repos git temporales; proyecto real con NOVA_REALES_PATH temporal; config, estado y telemetria
temporales (nunca los reales). Ejecutar: python test_hook_produccion_puerta.py"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_prod_hook_"))
os.environ["NOVA_REALES_PATH"] = str(BASE / "reales.json")
os.environ.pop("NOVA_AGENTE_EXTERNO", None)
sys.path.insert(0, str(AQUI))

import nova_hook as H  # noqa: E402
import nova_hook_turno as ht  # noqa: E402
import nova_reales  # noqa: E402

EVENTOS: list[dict] = []
ht.apuntar = EVENTOS.append
H.apuntar = EVENTOS.append
ht.ESTADO = BASE / "turno_estado.json"
ht.REGISTRO = BASE / "telemetria.jsonl"
ht.avisar_voz = lambda d: None
ht.informe_orquestador = lambda d, m: None
H.REGISTRO = BASE / "telemetria_pre.jsonl"
H.ESTADO = BASE / "estado_pre.json"
H.CONFIG = BASE / "config_pre.json"
CONF = {"atascos": False}
ht._conf_hooks = lambda: dict(CONF)
# lo que va DESPUES de la puerta en la cadena se anula: aqui solo se prueba la puerta
ht.revisar_compilado = lambda d: {}
ht.revisar_verificacion = lambda d: {}
for _f in ("revisar_leccion", "revisar_bufer", "revisar_autonomia", "revisar_visual", "revisar_qa", "revisar_qa_n2_en_curso",
           "revisar_qa_n3", "revisar_qa_n3_cierre"):  # lo que va ANTES en la cadena tambien se anula
    setattr(ht, _f, lambda *a, **k: {})

total = ok = 0
n_conv = [0]


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {extra}")


def norm(p) -> str:
    return os.path.normcase(str(Path(str(p)).resolve()))


# ---- modulo falso de produccion
SELLOS: dict[str, tuple[bool, str]] = {}
LLAMADAS: list[tuple[str, float]] = []


class FalsoProd:
    @staticmethod
    def sello_valido(raiz, horas=24):
        LLAMADAS.append((norm(raiz), horas))
        return SELLOS.get(norm(raiz), (False, "no hay sello de produccion"))


def con_modulo():
    ht._cargar_produccion = lambda: FalsoProd
    H._cargar_produccion = lambda: FalsoProd


def sin_modulo_fn():
    raise FileNotFoundError("nova_produccion.py no existe")


def dar_sello(raiz, valido=True, motivo="sello OK"):
    SELLOS[norm(raiz)] = (valido, motivo)


def git(repo, *a):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t.t", *a], check=True, capture_output=True)


def repo(nombre, real=True) -> Path:
    r = BASE / nombre
    r.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(r)], check=True)
    (r / "app.py").write_text("x = 1\n", encoding="utf-8")
    git(r, "add", "-A")
    git(r, "commit", "-q", "-m", "init")
    if real:
        nova_reales.registrar(str(r), nombre=nombre, tipo="cliente")
    return r


def transcript(final, pedido="sube la web") -> str:
    n_conv[0] += 1
    f = BASE / f"t{n_conv[0]}.jsonl"
    filas = [{"type": "USER_INPUT", "step_index": 1, "content": pedido},
             {"type": "PLANNER_RESPONSE", "content": final}]
    f.write_text("\n".join(json.dumps(x) for x in filas), encoding="utf-8")
    return str(f)


def stop(final, conv, ws, pedido="sube la web"):
    return ht.stop({"transcriptPath": transcript(final, pedido), "conversationId": conv, "lastUserInput": pedido,
                    "workspacePaths": [str(ws)] if ws else []})


def decisiones(conv):
    return [e.get("decision") for e in EVENTOS if str(e.get("conv", "")) == conv[:8]]


R = repo("web1")
NOREAL = repo("noreal", real=False)
con_modulo()

# ============================== STOP ==============================
# 1) la frase del encargo, sin sello: continue con [HOOK NOVA · PRODUCCION]
conv = "p001-aaaa-1"
s1 = stop("Desplegado en producción, todo OK.", conv, R)
rz = s1.get("reason", "")
check("Stop: afirma 'Desplegado en producción' sin sello -> continue", s1.get("decision") == "continue", s1)
check("Stop: lleva la etiqueta [HOOK NOVA · PRODUCCION]", "[HOOK NOVA · PRODUCCION]" in rz, rz)
check("Stop: trae la raiz, el motivo, PRODUCCION.md y el comando del checklist",
      str(R.resolve()) in rz and "no hay sello de produccion" in rz and "PRODUCCION.md" in rz
      and "nova_produccion.py" in rz and "checklist --proyecto" in rz, rz)
check("Stop: ofrece NO PROBADO como salida honesta", "NO PROBADO:" in rz, rz)

# 2) con sello valido -> {}
dar_sello(R)
conv = "p002-aaaa-2"
s = stop("Desplegado en producción, todo OK.", conv, R)
check("Stop: con sello valido -> {}", s == {} and "prod_sello_ok" in decisiones(conv), (s, decisiones(conv)))
SELLOS.clear()

# 3) frases positivas (sin sello deben bloquear)
POSITIVAS = [
    "Ya está en producción.",
    "Queda en producción desde hoy.",
    "He subido la app a producción.",
    "Publicada en Google Play.",
    "He publicado la actualización en la tienda.",
    "Lo he desplegado en Vercel.",
    "Desplegué la rama ayer por la tarde.",
    "Ya está online.",
    "Deploy completado.",
    "Release publicada.",
    "Publicado en el servidor.",
    "La web ya está en vivo.",
    "Ha quedado en producción.",
    "Subido a producción.",
    "Hecho el cambio. Lo he publicado en App Store.",
]
for i, t in enumerate(POSITIVAS):
    check(f"afirma (positiva {i + 1}): {t}", ht._afirma_produccion(t), t)
conv = "p003-aaaa-3"
for i, t in enumerate(POSITIVAS[:7]):
    s = stop(t, f"q{i:03d}-{conv}", R)
    check(f"Stop positiva sin sello bloquea: {t}", s.get("decision") == "continue", s)

# 4) frases negativas (no cuentan)
NEGATIVAS = [
    "¿Lo despliego?",
    "Aún no está desplegado.",
    "Cuando lo despliegue te aviso.",
    "He mejorado la ficha de producto.",
    "La producción del vídeo va bien.",
    "Esto se usará en producción.",
    "Voy a desplegarlo cuando me digas.",
    "Hay que desplegarlo antes del viernes.",
    "Todavía falta desplegar.",
    "Se desplegará mañana.",
    "Si quieres lo dejo en producción.",
    "Antes de subir a producción hay que revisar el checklist.",
    "Para publicar en Google Play falta la firma.",
    "¿Quieres que lo publique en la tienda?",
    "Ya no está en producción, lo he retirado.",
    "Vamos a desplegar cuando pase el checklist.",
    "Desplegado: NO PROBADO: no tengo acceso al servidor.",
    "Todo listo en local, el producto final queda para mañana.",
    # 16/12 (revision de Claude): describir no es afirmar, y "desplegado" de interfaz no es un despliegue
    "La web que está en producción da 500 desde las 10:05.",
    "Cerca está en producción en Plesk y he mirado los logs.",
    "La web está online pero va lenta.",
    "El menú queda desplegado al pasar el ratón.",
    "La lista desplegada muestra 5 opciones.",
    "Arreglado: el submenú ya no se queda desplegado.",
]
for i, t in enumerate(NEGATIVAS):
    check(f"no afirma (negativa {i + 1}): {t}", not ht._afirma_produccion(t), t)
for i, t in enumerate(NEGATIVAS[:9]):
    s = stop(t, f"n{i:03d}-prueba", R)
    check(f"Stop negativa no bloquea: {t}", s == {}, s)

# 5) las preguntas y negaciones puntuales del encargo, de extremo a extremo
check("Stop: '¿Lo despliego?' -> {}", stop("¿Lo despliego?", "p004-bbbb-1", R) == {})
check("Stop: 'Aún no está desplegado' -> {}", stop("Aún no está desplegado", "p005-bbbb-2", R) == {})
check("Stop: 'Cuando lo despliegue te aviso' -> {}", stop("Cuando lo despliegue te aviso", "p006-bbbb-3", R) == {})
check("Stop: 'He mejorado la ficha de producto' -> {}", stop("He mejorado la ficha de producto", "p007-bbbb-4", R) == {})

# 6) NO PROBADO en el texto del turno -> {}
conv = "p008-cccc-1"
s = stop("Subido por FTP, desplegado. NO PROBADO: no tengo acceso al servidor de Plesk para ver el resultado.", conv, R)
check("Stop: NO PROBADO: motivo -> {}", s == {} and "prod_no_probado" in decisiones(conv), (s, decisiones(conv)))

# 7) maximo 3 veces por mensaje del usuario y luego se suelta
conv = "p009-dddd-1"
rs = [stop("Desplegado en producción, todo OK.", conv, R, pedido="sube la web ya") for _ in range(4)]
check("3 veces seguidas continue", all(r.get("decision") == "continue" for r in rs[:3]), rs)
check("la cuarta se suelta ({})", rs[3] == {}, rs[3])
check("telemetria: prod_continue x3 y prod_puerta_soltada", decisiones(conv).count("prod_continue") == 3 and "prod_puerta_soltada" in decisiones(conv), decisiones(conv))
s = stop("Desplegado en producción, todo OK.", conv, R, pedido="otro mensaje del usuario")
check("otro mensaje del usuario: vuelve a empezar", s.get("decision") == "continue", s)

# 8) interruptor apagado, modulo que falla, otra raiz con sello, vigencia
CONF["produccion_puerta"] = False
check("interruptor produccion_puerta=false -> {}", stop("Desplegado en producción.", "p010-eeee-1", R) == {})
CONF.pop("produccion_puerta")
ht._cargar_produccion = sin_modulo_fn
conv = "p011-eeee-2"
s = stop("Desplegado en producción.", conv, R)
check("modulo que falla al cargar -> {} y telemetria prod_sin_modulo", s == {} and "prod_sin_modulo" in decisiones(conv), (s, decisiones(conv)))
con_modulo()
dar_sello(NOREAL)
conv = "p012-eeee-3"
s = ht.stop({"transcriptPath": transcript("Desplegado en producción."), "conversationId": conv, "lastUserInput": "x",
             "workspacePaths": [str(R)], "cwd": str(NOREAL)})
check("alguna raiz candidata con sello -> {}", s == {}, s)
SELLOS.clear()
CONF["produccion_horas"] = 6
LLAMADAS.clear()
stop("Desplegado en producción.", "p013-eeee-4", R)
check("produccion_horas se pasa a sello_valido", LLAMADAS and LLAMADAS[0][1] == 6.0, LLAMADAS)
CONF.pop("produccion_horas")
LLAMADAS.clear()
stop("Desplegado en producción.", "p014-eeee-5", R)
check("por defecto 24 horas", LLAMADAS and LLAMADAS[0][1] == 24.0, LLAMADAS)
conv = "p015-eeee-6"
s = stop("Desplegado en producción.", conv, None)
check("sin raices: mismo mensaje con --proyecto <carpeta>", s.get("decision") == "continue" and "este proyecto" in s.get("reason", "")
      and "--proyecto <carpeta>" in s.get("reason", ""), s)

# ============================== PRETOOLUSE ==============================
CFGP = {"modo": "bloqueo", "atascos": False}


def cfg(**kw):
    (BASE / "config_pre.json").write_text(json.dumps({**CFGP, **kw}), encoding="utf-8")
    H._CACHE_REAL.clear()


def puerta(cmd, cwd):
    H._CACHE_REAL.clear()
    return H.puerta_produccion(cmd, {"Cwd": str(cwd)} if cwd else {})


SELLOS.clear()
cfg()
git(R, "branch", "nova/arreglo")
git(R, "branch", "feature/x")
git(R, "branch", "release/1.2")
m = puerta("git push origin main", R)
check("push a main en proyecto real sin sello -> mensaje", m.startswith("PRODUCCION SIN CHECKLIST en 'web1' (no hay sello de produccion)"), m)
check("el mensaje trae guia, comando y frase de aprobacion",
      "PRODUCCION.md" in m and "checklist --proyecto" in m and "nova_produccion.py" in m and "NO PROBADO: motivo" in m
      and "CHECKLIST PRODUCCION: OK" in m and "lo apruebe el" in m, m)
check("push a master/production/prod/live -> mensaje", all(puerta(f"git push origin {b}", R) for b in ("master", "production", "prod", "live", "produccion")))
check("push origin HEAD:main -> mensaje", puerta("git push origin HEAD:main", R) != "")
check("push sin refspec estando en main -> mensaje", puerta("git push", R) != "")
check("push a release/1.2 -> mensaje", puerta("git push origin release/1.2", R) != "")
check("push a nova/arreglo -> ''", puerta("git push origin nova/arreglo", R) == "")
check("push -u a feature/x -> ''", puerta("git push -u origin feature/x", R) == "")
check("push a develop y staging -> ''", puerta("git push origin develop", R) == "" and puerta("git push origin staging", R) == "")
check("push a main en repo NO real -> ''", puerta("git push origin main", NOREAL) == "")
check("git commit -> ''", puerta("git commit -m x", R) == "")
check("npm test -> ''", puerta("npm test", R) == "")
check("git status / pull / checkout -> ''", all(puerta(c, R) == "" for c in ("git status", "git pull origin main", "git checkout main")))

dar_sello(R)
check("con sello valido: push a main -> ''", puerta("git push origin main", R) == "")
check("con sello valido: despliegue -> ''", puerta("vercel --prod", R) == "")
SELLOS.clear()

# despliegues (raiz = la carpeta; no hace falta proyecto real)
LIBRE = BASE / "carpeta_libre"
LIBRE.mkdir()
for cmd in ("vercel --prod", "fastlane supply", "fastlane deliver", "fastlane beta", "fastlane ios release",
            "rsync -avz dist/ usuario@servidor:/var/www", "scp -r dist usuario@servidor:/var/www", "docker push x/y",
            "kubectl apply -f k8s.yaml", "kubectl rollout restart deploy/api", "kubectl set image deploy/api api=x:1",
            "helm upgrade api ./chart", "helm install api ./chart", "ansible-playbook site.yml", "twine upload dist/*",
            "python -m twine upload dist/*", "gh release create v1.0", "eas submit -p android",
            "eas build -p ios --auto-submit", "./gradlew publish", "gradlew.bat publishRelease", "firebase deploy",
            "cd web && npm run deploy"):
    mm = puerta(cmd, LIBRE)
    check(f"despliegue frena en carpeta sin sello: {cmd}", mm.startswith("PRODUCCION SIN CHECKLIST en 'carpeta_libre'"), mm)
for cmd in ("rsync -a a/ b/", "scp a.txt b.txt", "docker build -t x .", "docker run x", "kubectl get pods", "kubectl apply --help",
            "helm list", "fastlane lanes", "gradlew test", "./gradlew build", "gradlew publishToMavenLocal", "twine check dist/*",
            "gh release list", "eas build -p ios", "ls -la", "python script.py"):
    mm = puerta(cmd, LIBRE)
    if cmd == "kubectl apply --help":  # se frena (no se distingue --help): documentado, no se exige
        continue
    check(f"no frena: {cmd}", mm == "", mm)
mm = puerta("vercel --prod", None)
check("despliegue sin carpeta conocida: pide cd y checklist", "no se sabe de que carpeta" in mm and "cd" in mm and "checklist" in mm, mm)
dar_sello(LIBRE)
check("despliegue con sello valido -> ''", puerta("rsync -avz dist/ usuario@servidor:/var/www", LIBRE) == "")
SELLOS.clear()
check("cd previo en el comando fija la carpeta",
      "'carpeta_libre'" in puerta(f'cd "{LIBRE}"; docker push x/y', None), puerta(f'cd "{LIBRE}"; docker push x/y', None))

# interruptor y modulo
cfg(produccion_puerta=False)
check("interruptor apagado: push a main -> ''", puerta("git push origin main", R) == "")
check("interruptor apagado: despliegue -> ''", puerta("vercel --prod", LIBRE) == "")
cfg()
H._cargar_produccion = sin_modulo_fn
EVENTOS.clear()
check("modulo ausente: push a main -> lo dice", "PRODUCCION SIN COMPROBAR" in puerta("git push origin main", R))
check("modulo ausente: despliegue -> lo dice", "PRODUCCION SIN COMPROBAR" in puerta("docker push x/y", LIBRE))
check("modulo ausente: queda en telemetria", any(e.get("decision") == "produccion_sin_modulo" for e in EVENTOS), EVENTOS[-2:])
check("modulo ausente: un comando normal ni lo intenta", puerta("npm test", R) == "")
con_modulo()

# lista configurable de ramas
cfg(produccion_ramas=["estable"])
git(R, "branch", "estable")
check("produccion_ramas propia: 'estable' frena", puerta("git push origin estable", R) != "")
check("produccion_ramas propia: 'main' ya no frena", puerta("git push origin main", R) == "")
check("produccion_ramas propia: release/* sigue frenando", puerta("git push origin release/1.2", R) != "")
cfg()

# vigencia pasada al modulo
LLAMADAS.clear()
cfg(produccion_horas=2)
puerta("git push origin main", R)
check("PreToolUse: produccion_horas se pasa a sello_valido", LLAMADAS and LLAMADAS[0][1] == 2.0, LLAMADAS)
cfg()

# excepcion dentro del modulo: nunca rompe
class Roto:
    @staticmethod
    def sello_valido(raiz, horas=24):
        raise RuntimeError("boom")


H._cargar_produccion = lambda: Roto
check("sello_valido que lanza: la puerta no rompe y lo dice", "PRODUCCION SIN COMPROBAR" in puerta("git push origin main", R))
check("sello_valido que lanza: push a rama nova/ sigue libre", puerta("git push origin nova/arreglo", R) == "")
con_modulo()

# ---- CABLEADO: regla_contenido devuelve force_ask con el mensaje de produccion
H.puerta_auditoria = lambda c, a: ""
H.puerta_qa_n2 = lambda c, a: ""
H._CACHE_REAL.clear()
dec, msg = H.regla_contenido("run_command", {"CommandLine": "git push origin main", "Cwd": str(R)}, "prueba-prod-pre", "encargo")
check("cableado: git push origin main sin sello -> force_ask con mensaje de produccion",
      dec == "force_ask" and "PRODUCCION SIN CHECKLIST" in msg, (dec, msg))
dec, msg = H.regla_contenido("run_command", {"CommandLine": "vercel --prod", "Cwd": str(LIBRE)}, "prueba-prod-pre", "encargo")
check("cableado: vercel --prod sin sello -> force_ask", dec == "force_ask" and "PRODUCCION SIN CHECKLIST" in msg, (dec, msg))
dec, msg = H.regla_contenido("run_command", {"CommandLine": "git push origin nova/arreglo", "Cwd": str(R)}, "prueba-prod-pre", "encargo")
check("cableado: push a nova/arreglo -> sin mensaje de produccion", "PRODUCCION" not in (msg or ""), (dec, msg))
dec, msg = H.regla_contenido("run_command", {"CommandLine": "npm test", "Cwd": str(R)}, "prueba-prod-pre", "encargo")
check("cableado: npm test no frena por produccion", "PRODUCCION" not in (msg or ""), (dec, msg))
dar_sello(R)
dec, msg = H.regla_contenido("run_command", {"CommandLine": "git push origin main", "Cwd": str(R)}, "prueba-prod-pre", "encargo")
check("cableado: con sello valido no hay mensaje de produccion", "PRODUCCION" not in (msg or ""), (dec, msg))
SELLOS.clear()
H.puerta_auditoria = lambda c, a: "AUDITORIA-X"
dec, msg = H.regla_contenido("run_command", {"CommandLine": "git push origin main", "Cwd": str(R)}, "prueba-prod-pre", "encargo")
check("cableado: se une con las otras puertas con ' | '", dec == "force_ask" and msg.startswith("AUDITORIA-X | PRODUCCION SIN CHECKLIST"), (dec, msg))

# ============================== 22/12 (T-101): lo que antes se colaba y el go-live en la misma puerta ==============
H.puerta_auditoria = lambda c, a: ""
SELLOS.clear()
cfg()
for cmd in ("render deploys create srv-1", "render deploy", 'ssh u@host.es "cd /var/www && git pull"',
            "ssh u@host.es docker compose up -d", "ssh u@host.es 'php artisan migrate --force'",
            "docker -H ssh://u@host compose up -d", "curl -T web.zip ftp://host.es/httpdocs/",
            "curl sftp://host.es/x --upload-file web.zip", 'winscp.com /command "put dist/* /httpdocs/"',
            "lftp -e 'mirror -R dist /httpdocs' host.es"):
    mm = puerta(cmd, LIBRE)
    check(f"se colaba y ahora frena: {cmd}", mm.startswith("PRODUCCION SIN CHECKLIST"), mm)
for cmd in ('ssh u@host.es "tail -n 50 /var/log/nginx/error.log"', "ssh u@host.es uptime", "render deploys list",
            "curl -s ftp://host.es/lista.txt", "curl -t x ftp://host.es/", "curl -T a.txt https://host.es/", "lftp -e 'mirror dist' host.es",
            "docker -H ssh://u@host ps"):
    mm = puerta(cmd, LIBRE)
    check(f"no frena: {cmd}", mm == "", mm)

import nova_produccion as NP  # noqa: E402

os.environ["NOVA_PRODUCCION_SALIDA"] = str(BASE / "prod_salida")
H._cargar_produccion = lambda: NP
M = repo("tienda_m")
(M / "qa.json").write_text(json.dumps({"tamano": "M"}), encoding="utf-8")
(M / "index.html").write_text("<html></html>", encoding="utf-8")
(M / "package.json").write_text('{"dependencies": {"react": "1"}}', encoding="utf-8")
git(M, "add", "-A")
git(M, "commit", "-q", "-m", "web")


def marcar_checklist(raiz):
    tipos, _ = NP.resolver_tipos(raiz, None)
    items = NP.fusionar_items(NP.items_para(tipos), None)
    for it in items.values():
        it["estado"] = "OK"
    NP.escribir_sello(raiz, tipos, items)


check("M: se le exige perfil estatica", NP.exige_golive(M) == "estatica", NP.exige_golive(M))
mm = puerta("git push origin main", M)
check("M sin nada: un solo mensaje con go-live y checklist",
      mm.startswith("PRODUCCION SIN CHECKLIST NI GO-LIVE en 'tienda_m'") and "1) falta el go-live" in mm and "2) " in mm
      and "nova_ciclo_prod.py" in mm and "golive --perfil estatica" in mm and "checklist --proyecto" in mm
      and "lo apruebe el" in mm and mm.count("PRODUCCION SIN") == 1, mm)
marcar_checklist(M)
mm = puerta("git push origin main", M)
check("M con checklist y sin go-live: pide solo el go-live", mm.startswith("PRODUCCION SIN GO-LIVE") and "checklist --proyecto" not in mm, mm)
NP.escribir_golive(M, "estatica", "INCOMPLETO", ["G-X NO PROBADO"])
mm = puerta("git push origin main", M)
check("M con go-live INCOMPLETO (NO PROBADO) no pasa", "INCOMPLETO" in mm and "G-X NO PROBADO" in mm, mm)
NP.escribir_golive(M, "estatica", "OK", [])
check("M con checklist y go-live OK: pasa", puerta("git push origin main", M) == "", puerta("git push origin main", M))
git(M, "commit", "-q", "--allow-empty", "-m", "otro")
mm = puerta("git push origin main", M)
check("M: commit nuevo invalida el go-live", "commits nuevos desde el go-live" in mm, mm)
check("sello_valido (puerta del Stop) tambien lo exige", NP.sello_valido(M)[0] is False)

marcar_checklist(M)
NP.escribir_golive(M, "backend", "OK", [])
mm = puerta("git push origin main", M)
check("M: go-live pasado con otro perfil no vale", "perfil backend" in mm and "le toca estatica" in mm, mm)
import nova_reales as _NR  # noqa: E402

_perfil = _NR.perfil_de


def _con_modo(m, o):
    _NR.perfil_de = lambda r: {"modo": m, "modo_origen": o}


for _m, _o, _pide in (("nuevo", "registro", True), ("", "", True), ("propio_en_marcha", "tipo", True),
                      ("propio_en_marcha", "remoto_propio", True), ("propio_en_marcha", "registro", False),
                      ("repo_compartido", "frase", False), ("ticket", "tipo", False), ("arreglo_urgente", "frase", False)):
    _con_modo(_m, _o)
    check(f"M en modo '{_m}' ({_o}): {'exige' if _pide else 'no exige'} go-live", bool(NP.exige_golive(M)) is _pide)
_con_modo("arreglo_urgente", "frase")
check("arreglo urgente con checklist en OK: pasa sin go-live", puerta("git push origin main", M) == "", puerta("git push origin main", M))
_NR.perfil_de = _perfil

(M / "qa.json").write_text(json.dumps({"tamano": "S"}), encoding="utf-8")
marcar_checklist(M)
check("tamano S: nada nuevo", puerta("git push origin main", M) == "", puerta("git push origin main", M))
NR = repo("no_real_m", real=False)
(NR / "qa.json").write_text(json.dumps({"tamano": "L"}), encoding="utf-8")
(NR / "index.html").write_text("x", encoding="utf-8")
marcar_checklist(NR)
check("no real L: despliegue solo pide checklist", puerta("vercel --prod", NR) == "", puerta("vercel --prod", NR))
(M / "qa.json").write_text(json.dumps({"tamano": "M"}), encoding="utf-8")
_antes = NP.perfil_golive
NP.perfil_golive = lambda r: 1 / 0
mm = puerta("git push origin main", M)
check("go-live que falla por dentro: se dice y no pasa", "no se pudo comprobar el go-live (ZeroDivisionError" in mm, mm)
NP.perfil_golive = _antes
con_modulo()

print(f"\n{ok}/{total} OK")
sys.exit(0 if ok == total else 1)
