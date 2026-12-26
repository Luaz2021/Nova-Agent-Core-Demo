"""Tests del comprobador revisar_produccion.py y del campo `test` de nova_aprendido.py.
Ejecutar:  python -m unittest discover -s <esta carpeta> -p "test_revisar_produccion.py"   (sin dependencias)"""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[5]  # la carpeta de herramientas/ (instalada o en el repositorio)
NUCLEO = RAIZ / "nova_core" if (RAIZ / "nova_core").is_dir() else RAIZ.parent / "nova_core"
PLANT = Path(__file__).resolve().parents[1]


def cargar(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    m = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(NUCLEO))
    spec.loader.exec_module(m)
    return m


rp = cargar("revisar_produccion", RAIZ / "herramientas" / "proyecto" / "revisar_produccion.py")
ap = cargar("nova_aprendido_t", NUCLEO / "nova_aprendido.py")


def copiar(dst: Path, rel: str, src: Path, quitar_rellenar=True):
    t = src.read_text(encoding="utf-8")
    if quitar_rellenar:
        t = t.replace("RELLENAR", "valor real")
    d = dst / rel
    d.parent.mkdir(parents=True, exist_ok=True)
    d.write_text(t, encoding="utf-8")


def proyecto(tmp: Path, nivel: str, motor: str = "pg", restauracion: bool = True):
    """nivel: 'm' (backups) o 'l' (todo). motor: 'pg' o 'mariadb'. Usa las propias plantillas como si el proyecto las hubiera copiado."""
    if motor == "mariadb":
        copiar(tmp, "scripts/backup_mariadb.sh", PLANT / "backups" / "backup_mariadb.sh", False)
        if restauracion:
            copiar(tmp, "scripts/restaurar_prueba_mariadb.sh", PLANT / "backups" / "restaurar_prueba_mariadb.sh", False)
    else:
        copiar(tmp, "scripts/backup_postgres.sh", PLANT / "backups" / "backup_postgres.sh", False)
        copiar(tmp, "scripts/restaurar_prueba.sh", PLANT / "backups" / "restaurar_prueba.sh", False)
    copiar(tmp, "docs/06-backups.md", PLANT / "docs" / "06-backups.md")
    if nivel == "l":
        copiar(tmp, "app/logging_json.py", PLANT / "logs" / "python" / "logging_json.py", False)
        copiar(tmp, "docs/06-runbooks.md", PLANT / "docs" / "06-runbooks.md")
        copiar(tmp, "docs/07-slo.md", PLANT / "docs" / "07-slo.md")


class TComprobador(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.t = ""
        rp.tamano = lambda raiz: self.t

    def run_(self, tam):
        self.t = tam
        return rp.revisar(self.tmp)

    def test_sin_tamano_y_s_avisan_sin_fallo(self):
        for tam in ("", "S"):
            codigo, txt = self.run_(tam)
            self.assertEqual(codigo, 0)
            self.assertTrue(txt.startswith("AVISO"), txt)

    def test_m_completo(self):
        proyecto(self.tmp, "m")
        codigo, txt = self.run_("M")
        self.assertEqual((codigo, len(txt.splitlines())), (0, 1), txt)
        self.assertTrue(txt.startswith("OK"))

    def test_m_mariadb_completo(self):
        proyecto(self.tmp, "m", "mariadb")
        codigo, txt = self.run_("M")
        self.assertEqual((codigo, len(txt.splitlines())), (0, 1), txt)
        self.assertTrue(txt.startswith("OK"))

    def test_m_mariadb_sin_restauracion_falla(self):
        proyecto(self.tmp, "m", "mariadb", restauracion=False)
        codigo, txt = self.run_("M")
        self.assertEqual(codigo, 1)
        self.assertIn("restauracion", txt)
        self.assertNotIn("sin script de backup cifrado", txt)

    def test_m_no_exige_cosas_de_l(self):
        proyecto(self.tmp, "m")
        self.assertEqual(self.run_("M")[0], 0)

    def test_m_incompleto_detalla(self):
        codigo, txt = self.run_("M")  # vacio
        self.assertEqual(codigo, 1)
        for frag in ("backup cifrado", "restauracion", "06-backups.md"):
            self.assertIn(frag, txt)

    def test_m_doc_sin_rellenar_falla(self):
        proyecto(self.tmp, "m")
        copiar(self.tmp, "docs/06-backups.md", PLANT / "docs" / "06-backups.md", quitar_rellenar=False)
        codigo, txt = self.run_("M")
        self.assertEqual(codigo, 1)
        self.assertIn("RELLENAR", txt)

    def test_l_completo(self):
        proyecto(self.tmp, "l")
        codigo, txt = self.run_("L")
        self.assertEqual((codigo, len(txt.splitlines())), (0, 1), txt)
        self.assertIn("runbooks", txt)

    def test_l_incompleto_detalla_y_m_pasa(self):
        proyecto(self.tmp, "m")
        codigo, txt = self.run_("L")
        self.assertEqual(codigo, 1)
        for frag in ("correlation_id", "06-runbooks.md", "07-slo.md"):
            self.assertIn(frag, txt)
        self.assertNotIn("06-backups.md", txt)

    def test_l_logs_node_cjs_cuentan(self):
        # Probado en Docker (15/12/2026): en una app Node ESM ("type": "module") el modulo va como .cjs
        proyecto(self.tmp, "l")
        (self.tmp / "app" / "logging_json.py").unlink()
        copiar(self.tmp, "src/logging_json.cjs", PLANT / "logs" / "node" / "logging_json.js", False)
        codigo, txt = self.run_("L")
        self.assertEqual(codigo, 0, txt)

    def test_l_logs_en_tests_no_cuentan(self):
        proyecto(self.tmp, "l")
        (self.tmp / "app" / "logging_json.py").rename(self.tmp / "app" / "test_logging_json.py")
        codigo, txt = self.run_("L")
        self.assertEqual(codigo, 1)
        self.assertIn("correlation_id", txt)


class TCampoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        base = {"tema": "backend", "origen": "nova", "cuando": "c", "error": "e", "regla": "r", "comprobacion": "k",
                "veces": 1, "fechas": ["2026-12-15"], "prioridad": "media", "estado": "activa", "freno": ""}
        self.reglas = [
            dict(base, id="backend-001"),  # regla de siempre, sin campos nuevos
            dict(base, id="backend-002", incidente="INC-0001", proyecto="pm"),
            dict(base, id="backend-003", incidente="INC-0002", proyecto="pm", test="tests/test_x.py::test_y"),
            dict(base, id="backend-004", incidente="INC-0003", proyecto="ps"),
            dict(base, id="backend-005", incidente="INC-0004", proyecto="pl", test="  "),
        ]
        ap.DATASET = self.tmp / "aprendido.jsonl"
        ap.DATASET.write_text("\n".join(json.dumps(r) for r in self.reglas), encoding="utf-8")
        ap.INBOX = self.tmp / "inbox.md"
        tam = {"pm": "M", "ps": "S", "pl": "L"}
        ap._tamano_proyecto = lambda p: tam.get(p, "")

    def test_carga_y_campos_opcionales(self):
        rs = ap.cargar()
        self.assertEqual(len(rs), 5)
        self.assertEqual(rs[2]["test"], "tests/test_x.py::test_y")

    def test_test_debe_ser_texto(self):
        ap.DATASET.write_text(json.dumps(dict(self.reglas[0], test=["a"])), encoding="utf-8")
        with self.assertRaises(ValueError):
            ap.cargar()

    def test_sin_test_solo_m_y_l(self):
        ids = [r["id"] for r in ap.incidentes_sin_test(ap.cargar())]
        self.assertEqual(ids, ["backend-002", "backend-005"])  # no 001 (sin incidente), 003 (con test), 004 (S)

    def test_estado_los_lista(self):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            ap.estado()
        self.assertIn("SIN test", buf.getvalue())
        self.assertIn("backend-002", buf.getvalue())
        self.assertNotIn("backend-003 (", buf.getvalue())

    def test_bloque_de_reglas_antiguas_no_cambia_y_la_nueva_muestra_test(self):
        rs = ap.cargar()
        antigua = [l for l in ap.bloque("backend", rs[:1]).splitlines() if "backend-001" in l][0]
        self.assertTrue(antigua.endswith("_(x1, backend-001)_"))
        nueva = ap.bloque("backend", rs[2:3])
        self.assertIn("Test: `tests/test_x.py::test_y`", nueva)


if __name__ == "__main__":
    unittest.main()
