"""nova_auditoria.py contra dos proyectos inventados de pruebas_auditoria/: uno con fallos puestos a proposito y el mismo, bien hecho.

Cada fallo sembrado tiene que salir y el limpio no puede dar falsos positivos de Nivel 2. Se copian a una carpeta temporal.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

AQUI = Path(__file__).resolve().parent
CLAVE = "sk-" + "proj-" + "abcdefghijklmnopqrstuvwx1234"  # inventada; se pone al copiar para que no este en ningun archivo

# (archivo, regla nivel 2 o texto del hallazgo viejo, minimo de hallazgos)
ESPERADO = [
    ("server.js", "cors-credenciales", 1), ("server.js", "mass-assign", 1), ("server.js", "ssrf", 1),
    ("server.js", "open-redirect", 1), ("server.js", "path-traversal", 2), ("server.js", "jwt-decode", 1),
    ("server.js", "jwt-none", 1), ("server.js", "cookie-flags", 1), ("server.js", "proto-pollution", 1),
    ("server.js", "upload-sin-limites", 1),
    ("cliente.js", "token-storage", 1), ("cliente.js", "supabase-navegador", 1),
    ("ia.js", "llm-sumidero", 1),
    ("app.py", "mass-assign", 1), ("app.py", "ssrf", 1), ("app.py", "open-redirect", 1), ("app.py", "path-traversal", 1),
    ("app.py", "jwt-noverify", 1), ("app.py", "cookie-flags", 1),
    ("page.php", "open-redirect", 1), ("page.php", "path-traversal", 1),
    ("vite.config.js", "sourcemap-config", 1), ("next.config.js", "sourcemap-config", 1),
    ("dist/app.js.map", "sourcemap-publico", 1),
    (".github/workflows/ci.yml", "wf-prt-checkout", 1), (".github/workflows/ci.yml", "wf-inyeccion", 1),
    ("Dockerfile", "docker-latest", 1), ("Dockerfile", "docker-secreto", 1), ("Dockerfile", "docker-root", 1),
]
# reglas viejas (que siguen funcionando): (archivo, texto dentro de "Que")
ESPERADO_VIEJO = [
    ("server.js", "SQL con datos de la peticion"), ("server.js", "eval / new Function"),
    ("server.js", "secreto escrito en el codigo"), ("server.js", "CORS abierto"),
    ("app.py", "comando de sistema con shell"), ("app.py", "modo DEBUG activo"),
]
LINEA_FIJA = "gemini-owasp-sentinel"


@pytest.fixture(scope="module")
def informe(tmp_path_factory):
    def correr(proyecto: str) -> tuple[list[dict], str]:
        copia = tmp_path_factory.mktemp("auditoria") / proyecto
        shutil.copytree(AQUI / "pruebas_auditoria" / proyecto, copia)
        servidor = copia / "server.js"
        servidor.write_text(servidor.read_text(encoding="utf-8").replace("CLAVE_DE_MENTIRA", CLAVE), encoding="utf-8")
        salida = copia.with_suffix(".md")
        p = subprocess.run([sys.executable, str(AQUI / "nova_auditoria.py"), str(copia), "--salida", str(salida)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=280)
        assert salida.is_file(), p.stdout + p.stderr
        texto = salida.read_text(encoding="utf-8")
        filas = re.findall(r"(?m)^\| \d+ \| \w+ \| ([^|]+) \| (.+?) \| `([^`]*)` \| ", texto)
        return [{"capa": c.strip(), "que": q, "donde": re.sub(r":\d+.*$", "", d.replace("\\", "/"))} for c, q, d in filas], texto
    return {p: correr(p) for p in ("proyecto_sembrado", "proyecto_limpio")}


@pytest.mark.parametrize("archivo,regla,minimo", ESPERADO)
def test_detecta_lo_sembrado(informe, archivo, regla, minimo):
    filas = informe["proyecto_sembrado"][0]
    assert sum(f["capa"] == "Nivel 2" and f["donde"] == archivo and f["que"].startswith(f"[{regla}]") for f in filas) >= minimo


@pytest.mark.parametrize("archivo,texto", ESPERADO_VIEJO)
def test_detecta_con_las_reglas_de_linea(informe, archivo, texto):
    assert any(f["donde"] == archivo and texto in f["que"] for f in informe["proyecto_sembrado"][0])


def test_el_limpio_no_da_falsos_positivos(informe):
    assert [f for f in informe["proyecto_limpio"][0] if f["capa"] == "Nivel 2"] == []


@pytest.mark.parametrize("proyecto", ["proyecto_sembrado", "proyecto_limpio"])
def test_el_informe_dice_lo_que_no_ha_mirado(informe, proyecto):
    assert LINEA_FIJA in informe[proyecto][1]
