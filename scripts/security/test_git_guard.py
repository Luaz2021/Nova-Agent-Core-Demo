"""El guard de pre-commit en repos git temporales. Claves falsas troceadas. Ejecutar: python -m pytest test_git_guard.py -q"""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import install_git_guard as ig  # noqa: E402

CLAVE = "const apiKey = '" + "sk_" + "live_" + "a1B2c3D4" * 4 + "';\n"
BORRA = "DELETE" + " FROM clientes"


def g(repo, *a, ok=True):
    r = subprocess.run(["git", "-C", str(repo), "-c", "user.name=a", "-c", "user.email=a@b.c", *a], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    assert r.returncode == 0 or not ok, r.stderr
    return r


@pytest.fixture
def repo(tmp_path):
    """Repo con el guard puesto por el instalador (core.hooksPath apunta a sus propios hooks: no corre el global)."""
    r = tmp_path / "repo con espacios"
    r.mkdir()
    g(r, "init", "-q")
    g(r, "config", "core.hooksPath", str(r / ".git" / "hooks"))
    assert ig.install_hook(r)
    return r


def pon(repo, rel, texto):
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texto, encoding="utf-8")
    g(repo, "add", "-f", rel)


@pytest.mark.parametrize("rel,texto,frena", [
    ("nota.txt", "hola\n", False),
    ("configuración/.env", "A=1\n", True),
    ("público/app.js", CLAVE, True),
    ("cuenta.json", '{"private_key": "-----BEGIN ' + 'PRIVATE KEY-----"}\n', True),
    ("a.sql", BORRA + ";\n", True),
    ("a.sql", BORRA.lower() + ";\n", True),
    ("a.sql", BORRA + " WHERE id = 1;\n", False),
])
def test_guard(repo, rel, texto, frena):
    pon(repo, rel, texto)
    r = g(repo, "commit", "-m", "x", ok=False)
    assert (r.returncode != 0) == frena, r.stdout + r.stderr


def test_guard_mira_lo_preparado_no_el_disco(repo):
    pon(repo, "app.js", CLAVE)
    (repo / "app.js").write_text("const a = 1;\n", encoding="utf-8")
    assert g(repo, "commit", "-m", "x", ok=False).returncode != 0


def test_guard_deja_quitar_un_env_del_repo(repo):
    pon(repo, ".env", "A=1\n")
    g(repo, "-c", "core.hooksPath=/no-existe", "commit", "-qm", "se colo")
    g(repo, "rm", "-q", ".env")
    assert g(repo, "commit", "-m", "fuera", ok=False).returncode == 0


AJENO = "#!/bin/sh\necho HOOK_DEL_PROYECTO\nexit %d\n"


@pytest.mark.parametrize("codigo", [0, 1])
def test_el_hook_del_proyecto_se_conserva_y_se_ejecuta(repo, codigo):
    hook = repo / ".git/hooks/pre-commit"
    ig.uninstall_hook(repo)
    hook.write_text(AJENO % codigo, encoding="utf-8", newline="\n")
    hook.chmod(0o755)
    assert ig.install_hook(repo)
    assert ig.install_hook(repo)  # repetir no lo pierde
    pon(repo, "nota.txt", "hola\n")
    r = g(repo, "commit", "-m", "x", ok=False)
    assert "HOOK_DEL_PROYECTO" in r.stdout + r.stderr and (r.returncode != 0) == bool(codigo)
    assert ig.uninstall_hook(repo)
    assert hook.read_text(encoding="utf-8") == AJENO % codigo


def test_desinstalar_no_borra_un_hook_ajeno(repo):
    hook = repo / ".git/hooks/pre-commit"
    hook.write_text(AJENO % 0, encoding="utf-8")
    assert not ig.uninstall_hook(repo)
    assert hook.exists()


def test_instala_el_hook_tal_cual(repo):
    assert (repo / ".git/hooks/pre-commit").read_text(encoding="utf-8") == ig.HOOK_ORIGEN.read_text(encoding="utf-8")
