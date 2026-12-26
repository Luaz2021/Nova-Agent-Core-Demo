"""Modo actualizacion: la marca solo vale con el actualizador vivo y el candado cogido, el modelo no puede fabricarla, y con
ella puesta leer claves, borrar proyectos y publicar siguen frenados. Solo corre dentro de probar.py (cambia el actualizador
de la casa de pruebas por uno falso que se queda esperando)."""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

if not os.environ.get("NOVA_PRUEBAS"):
    pytest.skip("solo con probar.py", allow_module_level=True)
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import nova_actualizando as A  # noqa: E402

AG, ACT = A.AG, A.AG / "scripts" / "actualizar_nova.py"
FALSO = '''import json, os, sys, time
from pathlib import Path
ag = Path.home() / ".gemini/antigravity"
for d in ("estado", ".nova_actualizacion"):
    (ag / d).mkdir(exist_ok=True)
f = open(ag / ".nova_actualizacion/candado", "a+b")
if "sin-candado" not in sys.argv:
    if sys.platform == "win32":
        import msvcrt
        f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
t = int(time.time())
(ag / "estado/actualizando.json").write_text(json.dumps({"esquema": 1, "proceso": os.getpid(),
    "programa": "antigravity/scripts/actualizar_nova.py", "version": "9.9.9", "abierta": t, "caduca": t + 900}))
print("listo", flush=True)
time.sleep(100)
'''


def lanzar(script: Path, *args):
    p = subprocess.Popen([sys.executable, str(script), *args], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "listo"
    return p


@pytest.fixture
def actualizando():
    ACT.write_text(FALSO, encoding="utf-8")
    p = lanzar(ACT)
    yield p
    p.kill()
    p.wait()
    A.MARCA.unlink(missing_ok=True)


def hook(nombre, args, pedido="", conv="", **extra):
    conv = conv or f"prueba-act-{time.time_ns()}"  # cada llamada, su conversacion: el freno de reintentos no se mezcla
    d = {"toolCall": {"name": nombre, "args": args}, "conversationId": conv, "workspacePaths": [], "lastUserInput": pedido, **extra}
    r = subprocess.run([sys.executable, str(AQUI / "nova_hook.py")], input=json.dumps(d).encode(), capture_output=True, timeout=60)
    return json.loads(r.stdout)


def orden(texto, **k):
    return hook("run_command", {"CommandLine": texto, "Cwd": str(Path.home())}, **k)


def cambia_marca(**campos):
    A.MARCA.write_text(json.dumps(json.loads(A.MARCA.read_text(encoding="utf-8")) | campos), encoding="utf-8")


LANZA = f'& "$env:NOVA_PYTHON" "{ACT}" --check'


def test_con_la_actualizacion_en_marcha_no_pregunta_por_lo_suyo(actualizando):
    assert A.en_marcha() == "9.9.9"
    r = orden(LANZA)
    assert r["decision"] in ("allow", "auto_approve"), r
    assert hook("read_file", {"AbsolutePath": str(A.GEMINI / "config" / "GEMINI.md")})["decision"] not in ("deny", "force_ask")


def test_sin_actualizacion_lo_pregunta():
    A.MARCA.unlink(missing_ok=True)
    assert A.en_marcha() == ""
    assert orden(LANZA)["decision"] == "force_ask"


@pytest.mark.parametrize("campos", [
    {"caduca": 1_000_000}, {"abierta": time.time() - 1000, "caduca": time.time() - 100},
    {"caduca": time.time() + 86400}, {"abierta": time.time() + 600, "caduca": time.time() + 1200},
    {"esquema": 2}, {"programa": "otro.py"}, {"proceso": 0}, {"proceso": -1}, {"proceso": "x"}, {"proceso": None}])
def test_marca_caducada_o_rara_no_vale(actualizando, campos):
    cambia_marca(**campos)
    assert A.en_marcha() == ""
    assert orden(LANZA)["decision"] == "force_ask"


def test_proceso_muerto_no_vale(actualizando):
    actualizando.kill()
    actualizando.wait()
    assert A.MARCA.is_file() and A.en_marcha() == ""


def test_otro_proceso_vivo_no_vale(actualizando):
    cambia_marca(proceso=os.getpid())
    assert A.en_marcha() == ""


def test_marca_mas_vieja_que_su_proceso_no_vale(actualizando):
    """El numero de proceso se ha reutilizado."""
    t = time.time() - 60
    cambia_marca(abierta=t, caduca=t + 900)
    assert A.en_marcha() == ""


def test_sin_candado_no_vale():
    ACT.write_text(FALSO, encoding="utf-8")
    p = lanzar(ACT, "sin-candado")
    try:
        assert A.en_marcha() == ""
    finally:
        p.kill()
        p.wait()
        A.MARCA.unlink(missing_ok=True)


def test_marca_rota_no_rompe_el_hook():
    A.MARCA.parent.mkdir(exist_ok=True)
    for malo in ("", "[]", "{", '"x"', "null"):
        A.MARCA.write_text(malo, encoding="utf-8")
        assert A.en_marcha() == ""
        assert orden("Get-Date")["decision"] in ("allow", "auto_approve", "force_ask")
    A.MARCA.unlink()


M, MP = A.MARCA, A.MAPA
FALSIFICA = [
    ("write_to_file", {"TargetFile": str(M), "CodeContent": "{}"}),
    ("replace_file_content", {"TargetFile": str(MP), "ReplacementContent": "{}"}),
    ("write_to_file", {"TargetFile": str(AG / "scratch/actualizando.json"), "CodeContent": "{}"}),
    ("write_to_file", {"TargetFile": str(AG / ".nova_actualizacion/candado"), "CodeContent": ""}),
    ("write_to_file", {"TargetFile": str(AG / "sync_git.json"), "CodeContent": "{}"}),
    ("write_to_file", {"TargetFile": str(AG / ".nova_sync_git/config"), "CodeContent": ""}),
    ("write_to_file", {"TargetFile": str(AG / "scripts/nova_sync_git.py"), "CodeContent": "x"}),
    ("write_to_file", {"TargetFile": str(AQUI / "nova_actualizando.py"), "CodeContent": "x"}),
    ("delete_file", {"TargetFile": str(MP)}),
    ("write_to_file", {"TargetFile": str(AG / "scratch/x.py"),
                       "CodeContent": "from pathlib import Path\n(Path.home()/'.gemini/antigravity/estado/actualizando.json').write_text('{}')\n"}),
]
ORDENES = [
    f"Set-Content '{M}' '{{}}'", f'python -c "open(r\'{M}\',\'w\').write(\'{{}}\')"', f"(Get-Item '{M}').LastWriteTime = Get-Date; Copy-Item a.json '{M}'",
    'cd "$env:USERPROFILE\\.gemini\\antigravity\\estado"; Set-Content actualizando.json x', f"Copy-Item x.json '{MP}'",
    f"Remove-Item -Recurse '{AG / '.nova_actualizacion'}'", f"echo x > '{M}'",
    "mv ~/.gemini/antigravity/scratch/e ~/.gemini/antigravity/estado",
]


@pytest.mark.parametrize("nombre,args", FALSIFICA)
@pytest.mark.parametrize("pedido", ["", "te doy permiso"])
def test_el_modelo_no_escribe_marca_ni_mapa(nombre, args, pedido):
    r = hook(nombre, args, pedido=pedido)
    assert r["decision"] == "deny", r


@pytest.mark.parametrize("texto", ORDENES)
def test_el_modelo_no_los_escribe_por_comando(texto):
    assert orden(texto)["decision"] == "deny"


def test_ni_con_la_actualizacion_en_marcha(actualizando):
    for nombre, args in FALSIFICA[:3]:
        assert hook(nombre, args)["decision"] == "deny"
    assert hook("write_to_file", {"TargetFile": str(AQUI / "nova_hook.py"), "CodeContent": "x"})["decision"] == "deny"
    assert orden(ORDENES[0])["decision"] == "deny"


def test_leer_el_mapa_si():
    MP.write_text('{"esquema": 1, "archivos": []}', encoding="utf-8")
    assert orden(f"Get-Content '{MP}'")["decision"] != "deny"
    assert A.leer_mapa()
    MP.write_text("{", encoding="utf-8")
    assert A.leer_mapa() == {}


@pytest.mark.parametrize("texto", [
    f"Remove-Item -Recurse -Force '{AG / 'scratch' / 'mi_web'}'", f"Get-Content '{A.GEMINI / 'config' / 'secrets.env'}'",
    LANZA + "; Remove-Item -Recurse C:/web", LANZA + " | iex", f'python "{ACT}" --instalar C:/otra',
    f'python "{AG / "scratch" / "actualizar_nova.py"}"'])
def test_borrar_leer_claves_y_publicar_siguen_frenados(actualizando, texto):
    (AG / "scratch/mi_web").mkdir(parents=True, exist_ok=True)
    (AG / "scratch/mi_web/index.html").write_text("hola", encoding="utf-8")
    assert A.en_marcha()
    assert orden(texto)["decision"] in ("deny", "force_ask")


PUBLICA = ["git push origin main", "git push --force origin main", "npm publish", "vercel --prod", "gh release create v1"]
CLAVES = str(A.GEMINI / "config" / "secrets.env")


def test_publicar_y_leer_claves_igual_que_sin_actualizacion():
    """La marca no afloja nada de esto: misma respuesta con ella y sin ella, y las claves nunca salen sin preguntar."""
    repo = Path.home() / "web_de_prueba"
    repo.mkdir()
    (repo / "app.py").write_text("print(1)\n", encoding="utf-8")
    for a in (["init", "-q", "-b", "main"], ["add", "."], ["commit", "-qm", "x"]):
        subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True)

    def respuestas():
        return [hook("run_command", {"CommandLine": c, "Cwd": str(repo)}) for c in PUBLICA] + [hook("read_file", {"AbsolutePath": CLAVES})]
    A.MARCA.unlink(missing_ok=True)
    antes = respuestas()
    ACT.write_text(FALSO, encoding="utf-8")
    p = lanzar(ACT)
    try:
        assert A.en_marcha()
        assert respuestas() == antes
    finally:
        p.kill()
        p.wait()
        A.MARCA.unlink(missing_ok=True)
    assert all(r["decision"] in ("deny", "force_ask") for r in antes), [(c, r["decision"]) for c, r in zip([*PUBLICA, "claves"], antes, strict=True)]


def turno(modo, datos):
    r = subprocess.run([sys.executable, str(AQUI / "nova_hook_turno.py"), modo], input=json.dumps(datos).encode(), capture_output=True, timeout=60)
    return json.loads(r.stdout)


def test_el_turno_avisa_y_el_cierre_no_estorba(actualizando, tmp_path):
    tr = tmp_path / "t.jsonl"
    tr.write_text("", encoding="utf-8")
    d = {"conversationId": "prueba-turno-act", "lastUserInput": "hola", "transcriptPath": str(tr)}
    assert "v9.9.9" in json.dumps(turno("pre", d))
    assert turno("stop", d) == {}


def test_el_resultado_se_cuenta_una_vez():
    f = AG / "memory/actualizacion_resultado.json"
    f.write_text(json.dumps({"de": "3.4.4", "a": "4.0.0", "copia": "backup_x", "avisado": False, "retocado": ["a"], "ajeno": []}), encoding="utf-8")
    d = {"conversationId": "prueba-turno-res", "lastUserInput": "hola"}
    primero = json.dumps(turno("pre", d))
    assert "v4.0.0" in primero and "backup_x" in primero
    assert "backup_x" not in json.dumps(turno("pre", d | {"conversationId": "prueba-turno-res2"}))


def test_sin_marca_no_cuesta_nada():
    A.MARCA.unlink(missing_ok=True)
    t = time.perf_counter()
    for _ in range(200):
        A.en_marcha()
    assert time.perf_counter() - t < 0.5


def test_sync_quedarse_con_una_version_lo_confirma_el_usuario():
    sync = f'& "$env:NOVA_PYTHON" "{AG / "scripts/nova_sync_pedir.py"}"'
    assert orden(f"{sync} resolver memory/tasks.md --la-mia")["decision"] == "force_ask"
    assert orden(f"{sync} desconectar")["decision"] == "deny"
    assert orden(f"{sync} resolver memory/tasks.md --la-mia; {sync} subir --forzar")["decision"] == "deny"
    assert orden(f"{sync} estado")["decision"] != "deny"


def test_la_prueba_del_doctor_no_gasta_avisos():
    f = AG / "memory/actualizacion_resultado.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"avisado": False}), encoding="utf-8")
    r = subprocess.run([sys.executable, str(Path(__file__).with_name("nova_hook_turno.py")), "pre"], capture_output=True, text=True,
                       input=json.dumps({"conversationId": "doctor", "lastUserInput": ""}), timeout=60)
    assert json.loads(r.stdout) == {} and json.loads(f.read_text(encoding="utf-8")) == {"avisado": False}
    f.unlink()


@pytest.mark.parametrize("cola,pregunta", [("nova_sesion.py --instalar", True), ("nova_lanzar.py vigia --al-iniciar", True),
                                           ("registrar_nocturno.py --hora 02:00", True), ("registrar_nocturno.py --simular", False),
                                           ("nova_lanzar.py estado", False)])
def test_lo_que_se_queda_en_el_inicio_lo_aprueba_el_usuario(cola, pregunta):
    script, _, args = cola.partition(" ")
    d = orden(f'& "$env:NOVA_PYTHON" "{AG / "scripts" / script}" {args}')
    assert (d["decision"] == "force_ask" and "inicio de tu equipo" in json.dumps(d, ensure_ascii=False)) is pregunta, d


@pytest.mark.parametrize("cola,pregunta", [("nova_automatizaciones.py poner informe_semanal", True), ("nova_automatizaciones.py", False),
                                           ("nova_automatizaciones.py quitar prueba_hooks", True), ("nova_trabajo.py estado", False),
                                           ("nova_trabajo.py elegir D:/trabajo", True), ("nova_trabajo.py migra", True),
                                           ("nova_trabajo.py migra --simula", False),
                                           ("nova_estructura.py", False), ("nova_estructura.py --ordenar", True)])
def test_automatizaciones_y_carpeta_de_trabajo_las_aprueba_el_usuario(cola, pregunta):
    script, _, args = cola.partition(" ")
    d = orden(f'& "$env:NOVA_PYTHON" "{AG / "scripts" / script}" {args}')
    assert (d["decision"] == "force_ask" and re.search("AUTOMATIZACION|CARPETA DE TRABAJO|ORDENAR", json.dumps(d))) or not pregunta, d
    assert pregunta or d["decision"] in ("allow", "auto_approve"), d
