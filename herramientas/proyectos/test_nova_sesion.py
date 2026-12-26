"""Tests de nova_sesion.py con repos git temporales (incluye rutas con espacios)."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import nova_sesion as ns  # noqa: E402

PLANO = """# PLANO
## Zonas
```nova-zonas
delicada: src/auth/**
delicada: tests/**
permitido: src/**
permitido: docs/**
```
"""
ESTADO = """# ESTADO
## Fases
- [ ] Fase 1 base
- [~] Fase 2 login
"""


def g(cwd, *args):
    r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def commit(repo, archivo, texto, msg, autor="Companero"):
    p = repo / archivo
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texto, encoding="utf-8")
    g(repo, "add", "-A")
    g(repo, "-c", "core.hooksPath=" + os.devnull, "-c", f"user.name={autor}", "-c", "user.email=a@b.c", "commit", "-q", "-m", msg)
    return g(repo, "rev-parse", "--short", "HEAD")


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "Mis Documentos" / "Proyecto Con Espacios"
    r.mkdir(parents=True)
    g(r, "init", "-q", "-b", "main")
    commit(r, "PLANO.md", PLANO, "plano", "Ana")
    commit(r, "ESTADO.md", ESTADO, "estado", "Ana")
    return r


def run(*args):
    return ns.main([str(a) for a in args])


def test_coordinacion_en_repo_sin_estructura(repo):
    proyecto, coord = ns.resolver(repo)
    assert coord == repo.resolve() / "coordinacion"


def test_coordinacion_con_2_versiones(repo):
    (repo / "2_versiones" / "coordinacion").mkdir(parents=True)
    proyecto, coord = ns.resolver(repo)
    assert coord == repo.resolve() / "2_versiones" / "coordinacion"


def test_coordinacion_desde_subcarpeta_usa_raiz_repo(repo):
    sub = repo / "src"
    sub.mkdir()
    _, coord = ns.resolver(sub)
    assert coord == repo.resolve() / "coordinacion"


def test_iniciar_detecta_sin_registrar_y_marca_delicada(repo, capsys):
    commit(repo, "src/auth/login.py", "x=1", "toca login", "Companero")
    commit(repo, "src/otra.py", "x=1", "otra cosa", "Companero")
    assert run("iniciar", repo) == 0
    out = capsys.readouterr().out
    assert "CAMBIOS SIN REGISTRAR" in out
    assert "toca login" in out and "Companero" in out
    assert "DELICADA: src/auth/login.py" in out
    assert "[ ] Fase 1 base" in out
    # el estado local queda fuera del repo
    assert not list(repo.rglob("nova_sesion_estado.json")) or all(".git" in str(p) for p in repo.rglob("nova_sesion_estado.json"))
    assert g(repo, "status", "--porcelain") == ""


def test_iniciar_no_lista_commits_ya_registrados(repo, capsys):
    h = commit(repo, "src/a.py", "1", "registrada", "Nova")
    (repo / "coordinacion" / "sesiones").mkdir(parents=True)
    (repo / "coordinacion" / "sesiones" / "2026-12-19_1000_nova.md").write_text(
        f"# s\n- **Agente:** nova\n## Resumen\n\nhecho\n## Commits de la sesion\n- `{h}` registrada\n", encoding="utf-8")
    run("iniciar", repo)
    out = capsys.readouterr().out
    assert "registrada" not in out.split("CAMBIOS SIN REGISTRAR")[1]


def test_commit_solo_de_coordinacion_no_cuenta(repo, capsys):
    commit(repo, "coordinacion/sesiones/x.md", "# s", "solo-registro-xyz", "Nova")
    run("iniciar", repo)
    assert "solo-registro-xyz" not in capsys.readouterr().out.split("CAMBIOS SIN REGISTRAR")[1]


def test_cerrar_escribe_commits_archivos_y_delicadas(repo):
    run("iniciar", repo)
    h = commit(repo, "src/auth/login.py", "x", "cambia login", "Nova")
    (repo / "src" / "nuevo.py").write_text("y", encoding="utf-8")  # sin commitear
    assert run("cerrar", repo, "--agente", "claude", "--modelo", "opus", "--rol", "programador",
               "--resumen", "arreglo login", "--tests", "pytest: 12 passed", "--pendiente", "nada") == 0
    ficheros = list((repo / "coordinacion" / "sesiones").glob("*_claude.md"))
    assert len(ficheros) == 1
    t = ficheros[0].read_text(encoding="utf-8")
    assert f"`{h}` cambia login" in t
    assert "`src/auth/login.py`" in t and "`src/nuevo.py`" in t
    assert "## Zonas delicadas tocadas\n\n- `src/auth/login.py`" in t
    assert "pytest: 12 passed" in t and "NO EJECUTADOS" not in t
    assert "**Modelo:** opus" in t


def test_cerrar_sin_tests_escribe_no_ejecutados(repo):
    run("iniciar", repo)
    commit(repo, "src/a.py", "1", "algo")
    run("cerrar", repo, "--agente", "nova", "--modelo", "gemini", "--rol", "tester", "--resumen", "r")
    t = next((repo / "coordinacion" / "sesiones").glob("*.md")).read_text(encoding="utf-8")
    assert "# TESTS: NO EJECUTADOS" in t
    assert "Ninguna" in t


def test_cerrar_dos_veces_mismo_minuto_no_pisa(repo):
    for _ in range(2):
        run("cerrar", repo, "--agente", "a", "--modelo", "m", "--rol", "r", "--resumen", "x")
    assert len(list((repo / "coordinacion" / "sesiones").glob("*.md"))) == 2


def test_fase_archiva_y_actualiza_estado(repo):
    run("cerrar", repo, "--agente", "nova", "--modelo", "m", "--rol", "r", "--resumen", "hice el login")
    assert run("fase", repo, "--nombre", "Fase 2 login") == 0
    sd = repo / "coordinacion" / "sesiones"
    assert list(sd.glob("*.md")) == []
    assert len(list((sd / "_archivo" / "Fase-2-login").glob("*.md"))) == 1
    e = (repo / "ESTADO.md").read_text(encoding="utf-8")
    assert "## Resumen de sesiones archivadas" in e and "hice el login" in e
    assert "commit-fase:" in e
    assert "- [x] Fase 2 login" in e


def test_fase_acota_los_sin_registrar(repo, capsys):
    commit(repo, "src/a.py", "1", "antigua", "Companero")
    run("fase", repo, "--nombre", "Fase 1 base")
    run("iniciar", repo)
    out = capsys.readouterr().out
    assert "antigua" not in out.split("CAMBIOS SIN REGISTRAR")[1].replace("Fase: ", "")
    assert "ninguno" in out


def test_revisar_codigo_1_y_0(repo, capsys):
    g(repo, "checkout", "-q", "-b", "feature")
    commit(repo, "src/otra.py", "1", "normal")
    assert run("revisar", repo, "--base", "main") == 0
    commit(repo, "src/auth/login.py", "1", "delicada")
    assert run("revisar", repo, "--base", "main") == 1
    assert "SIN DECLARAR" in capsys.readouterr().out
    # con sesion que la declara en el cambio -> 0
    (repo / "coordinacion" / "sesiones").mkdir(parents=True)
    (repo / "coordinacion" / "sesiones" / "s.md").write_text(
        "## Zonas delicadas tocadas\n\n- `src/auth/login.py`\n", encoding="utf-8")
    assert run("revisar", repo, "--base", "main") == 0


def test_revisar_sin_base_usa_cambios_sin_commit_y_fuera_de_permitido(repo, capsys):
    (repo / "otro").mkdir()
    (repo / "otro" / "x.txt").write_text("1", encoding="utf-8")
    assert run("revisar", repo) == 0
    assert "otro/x.txt" in capsys.readouterr().out  # fuera de lo permitido, solo aviso
    (repo / "tests").mkdir()
    (repo / "tests" / "t.py").write_text("1", encoding="utf-8")
    assert run("revisar", repo) == 1


def test_revisar_base_inexistente(repo):
    assert run("revisar", repo, "--base", "no-existe") == 2


def test_glob_basico():
    assert ns.coincide("src/auth/**", "src/auth/a/b.py")
    assert ns.coincide("src/**", "src/x.py")
    assert not ns.coincide("src/auth/**", "src/otro/x.py")
    assert ns.coincide("*.env", "config/.env") or ns.coincide("*.env", "a.env")
    assert ns.coincide("**/secret.txt", "secret.txt")
    assert ns.coincide("tests/", "tests/t.py")


def test_iniciar_resume_sesiones_abiertas_y_ultima_fase(repo, capsys):
    """19/12: iniciar dice cuantas sesiones siguen abiertas y la ultima fase cerrada."""
    run("iniciar", repo)
    assert "Sesiones abiertas (sin archivar en una fase): 0 | ultima fase cerrada: (ninguna)" in capsys.readouterr().out
    run("cerrar", repo, "--agente", "Nova", "--modelo", "m", "--rol", "programador", "--resumen", "hice algo", "--tests", "pytest: 3 passed")
    run("iniciar", repo)
    assert "Sesiones abiertas (sin archivar en una fase): 1" in capsys.readouterr().out
    run("fase", repo, "--nombre", "Fase 1 base")
    run("iniciar", repo)
    out = capsys.readouterr().out
    assert "Sesiones abiertas (sin archivar en una fase): 0 | ultima fase cerrada: Fase 1 base" in out


# ---- 24/12/2026: huecos de la guardia vistos al probarla en un repo de verdad
SESION = "# Sesion\n\n## Zonas delicadas tocadas\n\n- `{}`\n"


@pytest.fixture
def con_auth(repo):
    commit(repo, "src/auth/login.py", "def entrar():\n    return 1\n" * 5, "auth", "Ana")
    g(repo, "branch", "base")
    return repo


def pon(repo, archivo, texto):
    p = repo / archivo
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texto, encoding="utf-8")


def test_revisar_sacar_archivo_de_la_zona_frena(con_auth, capsys):
    (con_auth / "src/otro").mkdir()
    g(con_auth, "mv", "src/auth/login.py", "src/otro/login.py")
    assert ns.main(["revisar", str(con_auth), "--staged"]) == 1
    g(con_auth, "-c", "core.hooksPath=" + os.devnull, "-c", "user.name=a", "-c", "user.email=a@b.c", "commit", "-qm", "mover")
    assert ns.main(["revisar", str(con_auth), "--base", "base"]) == 1
    assert "src/auth/login.py" in capsys.readouterr().out
    assert ns.main(["cerrar", str(con_auth), "--agente", "x", "--modelo", "m", "--rol", "r", "--resumen", "muevo login"]) == 0
    assert ns.main(["revisar", str(con_auth), "--base", "base"]) == 0  # declarado con la herramienta: pasa


def test_revisar_quitar_la_zona_del_plano_no_la_libra(con_auth):
    pon(con_auth, "PLANO.md", PLANO.replace("delicada: src/auth/**\n", ""))
    pon(con_auth, "src/auth/login.py", "x = 1\n")
    assert ns.main(["revisar", str(con_auth)]) == 1
    g(con_auth, "add", "-A")
    assert ns.main(["revisar", str(con_auth), "--staged"]) == 1
    commit(con_auth, "nota.txt", "x", "todo junto")
    assert ns.main(["revisar", str(con_auth), "--base", "base"]) == 1


def test_revisar_staged_mira_solo_lo_preparado(con_auth):
    ses = "coordinacion/sesiones/2026-12-24_1000_x.md"
    pon(con_auth, "src/auth/login.py", "x = 1\n")
    pon(con_auth, "src/web.py", "y = 1\n")
    g(con_auth, "add", "src/web.py")
    assert ns.main(["revisar", str(con_auth), "--staged"]) == 0  # lo delicado a medias no entra en este commit
    pon(con_auth, ses, SESION.format("src/auth/login.py"))
    g(con_auth, "add", "src/auth/login.py")
    assert ns.main(["revisar", str(con_auth), "--staged"]) == 1  # la sesion no se ha anadido
    g(con_auth, "add", ses)
    assert ns.main(["revisar", str(con_auth), "--staged"]) == 0


@pytest.mark.parametrize("texto,vale", [("- `src/a`", True), ("./src/a", True), ("src/a.", True), ("- src/a (nuevo)", True),
                                        ("src/a.js", False), ("src/ab", False), ("otro/src/a", False), ("src/a/b", False)])
def test_declarada_exige_la_ruta_exacta(texto, vale):
    assert ns.declarada("src/a", texto) is vale


def test_plantilla_pre_commit_usa_staged():
    p = Path(ns.__file__).parents[2] / "almacen/skills/estructura-proyectos/plantilla_profesional/pre-commit.plantilla"
    if not p.is_file():
        pytest.skip("la skill estructura-proyectos instalada no trae pre-commit.plantilla")
    assert "nova_sesion.py revisar . --staged" in p.read_text(encoding="utf-8")
