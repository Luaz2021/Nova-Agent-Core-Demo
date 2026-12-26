"""El Doctor de los tres sistemas: librerias, skills del usuario, vigilantes e IA local. Sin red: pip se simula.
Las ramas de macOS y Linux se ejecutan aqui con WIN = False; eso NO sustituye a probarlas en un Mac o un Linux de verdad."""
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
# probar.py deja un Doctor de mentira en el HOME temporal: se carga el del repositorio, y solo sus funciones (nunca main)
_f = (Path(os.environ["NOVA_REPO"]) / "scripts" if os.environ.get("NOVA_REPO") else AQUI) / "nova_doctor.py"
_spec = importlib.util.spec_from_file_location("nova_doctor_real", _f)
doc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(doc)


@pytest.fixture
def casa(tmp_path, monkeypatch):
    g = tmp_path / ".gemini"
    for n, v in (("GEMINI", g), ("AG", g / "antigravity"), ("MEM", g / "antigravity/memory")):
        monkeypatch.setattr(doc, n, v)
    doc.MEM.mkdir(parents=True)
    monkeypatch.setattr(doc, "res", [])
    return g


def notas() -> dict:
    return {r["area"]: (r["estado"], r["texto"]) for r in doc.res}


def escribe(p: Path, texto: str) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texto, encoding="utf-8")
    return p


class Pip:
    """Hace de pip: `fallan` = librerias imposibles; `compila` = solo van con --only-binary."""

    def __init__(self, fallan=(), compila=()):
        self.fallan, self.compila, self.hechas = set(fallan), set(compila), set()

    def __call__(self, *cmd, limite=0):
        cmd = [str(c) for c in cmd]
        if "pip" not in cmd:
            return 0, "3.14"
        binarias = {cmd[i + 1] for i, c in enumerate(cmd) if c == "--only-binary"}
        libs = ([x.strip() for x in Path(cmd[cmd.index("-r") + 1]).read_text(encoding="utf-8").splitlines() if x.strip()]
                if "-r" in cmd else [cmd[5]])
        nombres = {x.split("==")[0] for x in libs}
        if nombres & self.fallan:
            return 1, "ERROR: No matching distribution found"
        if roto := nombres & self.compila - binarias:
            return 1, "".join(f"ERROR: Failed building wheel for {x}\n" for x in roto)
        self.hechas |= nombres
        return 0, ""


@pytest.mark.parametrize("fallan,compila,rotas", [((), (), []), ((), ("lxml",), []), (("vosk",), ("lxml",), ["vosk==1"])])
def test_una_libreria_imposible_no_deja_sin_las_demas(tmp_path, monkeypatch, fallan, compila, rotas):
    pip = Pip(fallan, compila)
    monkeypatch.setattr(doc, "corre", pip)
    req = escribe(tmp_path / "r.txt", "pillow==1\nlxml==1\nvosk==1\n")
    assert doc.instalar_librerias(Path("py"), req) == rotas
    assert pip.hechas == {"pillow", "lxml", "vosk"} - set(fallan)


def test_modulos_que_faltan_importa_de_verdad(monkeypatch):
    monkeypatch.setattr(doc, "MODULOS", ["json", "no_existe_este_modulo"])
    assert doc.modulos_que_faltan(Path(sys.executable)) == ["no_existe_este_modulo"]


def test_python_posix_instala_una_vez_y_se_repite_si_cambia_la_lista(casa, monkeypatch):
    pip = Pip()
    monkeypatch.setattr(doc, "WIN", False)
    monkeypatch.setattr(doc, "corre", pip)
    monkeypatch.setattr(doc, "nova_python", lambda: Path("py"))
    monkeypatch.setattr(doc, "modulos_que_faltan", lambda py: [])
    (casa / "nova_env").mkdir()
    req = escribe(casa / "nova_core/requisitos_nova.txt", "pillow==1\n")
    doc.revisar_python(True)
    assert notas()["python"][0] == "ARREGLADO"
    pip.hechas.clear()
    doc.revisar_python(True)
    assert notas()["python"][0] == "OK" and not pip.hechas
    req.write_text("pillow==2\n", encoding="utf-8")
    doc.revisar_python(False)
    assert notas()["python"][0] == "AVISO" and not pip.hechas
    doc.revisar_python(True)
    assert pip.hechas == {"pillow"}
    pip.fallan = {"vosk"}
    req.write_text("pillow==2\nvosk==1\n", encoding="utf-8")
    doc.revisar_python(True)
    pip.hechas.clear()
    doc.revisar_python(True)  # lo que no existe para este sistema se dice, y no se reintenta cada vez
    assert notas()["python"][0] == "AVISO" and "vosk" in notas()["python"][1] and not pip.hechas


def test_python_que_no_arranca_se_aparta_no_se_borra(casa, monkeypatch):
    escribe(casa / "nova_env/pyvenv.cfg", "x")
    monkeypatch.setattr(doc, "WIN", False)
    monkeypatch.setattr(doc, "corre", lambda *a, limite=0: (1, "roto"))
    monkeypatch.setattr(doc, "nova_python", lambda: Path("py") if (casa / "nova_env").exists() else None)
    doc.revisar_python(True)
    assert len(list(casa.glob("nova_env.roto-*/pyvenv.cfg"))) == 1
    assert notas()["python"][0] == "FALLA"  # no se pudo rehacer: se dice


def test_skill_del_usuario_con_nombre_de_nova_se_queda(casa):
    for n in ("igual", "vieja", "suya"):
        escribe(casa / f"antigravity/almacen/skills/{n}/SKILL.md", "de nova")
    escribe(casa / "config/skills/igual/SKILL.md", "de nova")
    escribe(casa / "config/skills/vieja/SKILL.md", "version anterior de nova")
    suya = escribe(casa / "config/skills/suya/SKILL.md", "la hizo el usuario")
    escribe(casa / "antigravity/mapa_local.json", json.dumps({"archivos": [{"ruta": "config/skills/vieja/SKILL.md", "origen": "nova"}]}))
    doc.revisar_skills_sueltas(True)
    assert suya.read_text(encoding="utf-8") == "la hizo el usuario"
    assert not (casa / "config/skills/igual").exists() and not (casa / "config/skills/vieja").exists()
    assert "suya" in notas()["skills_propias"][1]


def test_ia_local_solo_falla_si_el_usuario_la_eligio(casa, monkeypatch):
    monkeypatch.setattr(doc, "WIN", False)
    monkeypatch.setattr(doc, "modelos_ollama", lambda: None)
    monkeypatch.setattr(doc, "encender_ollama", lambda: None)
    doc.revisar_ollama(True)
    assert notas()["ollama"][0] == "AVISO"
    escribe(casa / "antigravity/memory/perfil_usuario.json", json.dumps({"ia_local": {"instalada": True, "coder": "a:1", "vl": "b"}}))
    doc.revisar_ollama(True)
    assert notas()["ollama"][0] == "FALLA"
    monkeypatch.setattr(doc, "modelos_ollama", lambda: ["a:1"])
    doc.revisar_ollama(True)
    assert notas()["ollama"] == ("FALLA", "faltan modelos: b (instalar con: ollama pull <modelo>)")
    monkeypatch.setattr(doc, "modelos_ollama", lambda: ["a:1", "b:latest"])
    doc.revisar_ollama(True)
    assert notas()["ollama"][0] == "OK"


def hooks(casa, codigo: str, limite: int = 30) -> None:
    f = escribe(casa / "nova_hook.py", codigo)
    escribe(casa / "nova_hook_turno.py", "print('{}')")
    py = f'"{sys.executable}"'
    escribe(casa / "config/hooks.json", json.dumps({
        "nova-guardia-herramientas": {"PreToolUse": [{"hooks": [{"command": f'{py} "{f}"', "timeout": limite}]}]},
        "nova-correccion-codigo-chat": {"Stop": []},
        "nova-recordatorio-codigo": {"PreInvocation": [{"command": f'{py} "{casa / "nova_hook_turno.py"}" pre'}]}}))


def test_vigilantes_registrados_pero_mudos_son_un_fallo(casa):
    hooks(casa, "print('{\"decision\": \"allow\"}')")
    assert doc.hooks_ok() and doc.hooks_contestan() == ""
    hooks(casa, "raise SystemExit('se rompio')")
    assert "se rompio" in doc.hooks_contestan()
    doc.revisar_hooks(False)
    assert notas()["hooks"][0] == "FALLA"
    hooks(casa, "", limite=10)
    assert not doc.hooks_ok()


def test_sync_por_git_no_pide_carpeta_y_avisa_de_los_bloqueados(casa):
    escribe(casa / "config/nova_sync.json", json.dumps({"tipo": "git"}))
    doc.revisar_sync()
    assert all("carpeta" not in t for _, t in notas().values())
    escribe(casa / "antigravity/memory/sync_status.json", json.dumps({"Estado": "BLOQUEADOS"}))
    doc.revisar_sync()
    assert notas()["sync"][0] == "AVISO" and "sincroniza" in notas()["sync"][1]


def test_los_vigilantes_de_verdad_contestan(monkeypatch):
    """Con el HOME temporal de probar.py: se registran con el instalador de hooks y se prueban las ordenes reales."""
    if not doc.casa_de_pruebas():
        pytest.skip("solo con el HOME temporal de probar.py")
    monkeypatch.setattr(doc, "res", [])
    doc.revisar_hooks(True)
    assert notas()["hooks"][0] in ("OK", "ARREGLADO"), notas()
