"""Pruebas del paso jdbc del QA nivel 1 (15/12, leccion backend-002): recursos JDBC sin cerrar y setAutoCommit(false)
sin restaurar. Se prueba paso_jdbc directamente con archivos temporales y, al final, que _nivel1 lo llama (repo git temporal).
Ejecutar: python test_qa_jdbc.py"""
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import test_qa as T  # noqa: E402  (entorno temporal, repo() y tocar())
import qa  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="nova_qa_jdbc_"))


def correr(nombre: str, src: str):
    """Escribe un archivo en una carpeta temporal y ejecuta paso_jdbc. Devuelve (Res, lista de mensajes de error)."""
    p = TMP / nombre
    p.write_text(src, encoding="utf-8")
    r = qa.Res()
    qa.paso_jdbc(TMP, [p], r)
    return r, [e["mensaje"] for e in r.errores]


def clase(cuerpo: str) -> str:
    return "public class Repo {\n    DataSource ds;\n\n    void m() throws Exception {\n" + cuerpo + "\n    }\n}\n"


class TestJdbc(unittest.TestCase):
    def test_try_with_resources_ok(self):
        r, e = correr("A.java", clase(
            "        try (Connection c = ds.getConnection();\n"
            "             PreparedStatement ps = c.prepareStatement(\"select 1\")) {\n"
            "            try (ResultSet rs = ps.executeQuery()) { rs.next(); }\n        }"))
        self.assertEqual(e, [])
        self.assertEqual(r.pasos, ["jdbc: 1 .java, 0 hallazgos"])

    def test_try_finally_con_close_ok(self):
        _, e = correr("B.java", clase(
            "        Connection c = ds.getConnection();\n        try {\n            c.createStatement();\n"
            "        } finally {\n            c.close();\n        }"))
        self.assertEqual(e, [])

    def test_helper_cerrar_en_finally_ok(self):
        _, e = correr("B2.java", clase(
            "        Connection c = ds.getConnection();\n        try {\n            c.commit();\n"
            "        } finally {\n            cerrar(c);\n        }"))
        self.assertEqual(e, [])

    def test_get_connection_sin_cerrar_error_con_linea(self):
        _, e = correr("C.java", clase("        Connection c = ds.getConnection();\n        c.commit();"))
        self.assertEqual(len(e), 1, e)
        self.assertTrue(e[0].startswith("C.java:5 "), e[0])
        self.assertIn("try-with-resources", e[0])

    def test_prepare_statement_fuera_del_try_error(self):
        _, e = correr("D.java", clase(
            "        try (Connection c = ds.getConnection()) {\n"
            "            PreparedStatement ps = c.prepareStatement(\"select 1\");\n            ps.execute();\n        }"))
        self.assertEqual(len(e), 1, e)
        self.assertIn("PreparedStatement 'ps'", e[0])
        self.assertTrue(e[0].startswith("D.java:6 "), e[0])

    def test_resultset_se_da_por_cerrado_con_su_statement(self):
        _, e = correr("D2.java", clase(
            "        try (Connection c = ds.getConnection(); PreparedStatement ps = c.prepareStatement(\"x\")) {\n"
            "            ResultSet rs = ps.executeQuery();\n            rs.next();\n        }"))
        self.assertEqual(e, [])

    def test_resultset_suelto_error(self):
        _, e = correr("D3.java", clase("        ResultSet rs = ps.executeQuery();\n        rs.next();"))
        self.assertEqual(len(e), 1, e)

    def test_autocommit_sin_restaurar_error(self):
        _, e = correr("E.java", clase(
            "        try (Connection c = ds.getConnection()) {\n            c.setAutoCommit(false);\n"
            "            c.commit();\n        }"))
        self.assertEqual(len(e), 1, e)
        self.assertIn("setAutoCommit(false)", e[0])
        self.assertTrue(e[0].startswith("E.java:6 "), e[0])

    def test_autocommit_restaurado_en_finally_ok(self):
        _, e = correr("F.java", clase(
            "        try (Connection c = ds.getConnection()) {\n            try {\n                c.setAutoCommit(false);\n"
            "                c.commit();\n            } finally {\n                c.setAutoCommit(true);\n            }\n        }"))
        self.assertEqual(e, [])

    def test_return_get_connection_ok(self):
        _, e = correr("G.java", "public class F {\n    Connection abrir() throws Exception {\n"
                                "        return ds.getConnection();\n    }\n}\n")
        self.assertEqual(e, [])

    def test_campo_de_clase_no_se_analiza(self):
        _, e = correr("H.java", "public class F {\n    private Connection conexion = ds.getConnection();\n}\n")
        self.assertEqual(e, [])

    def test_comentarios_y_textos_se_ignoran(self):
        _, e = correr("I.java", clase(
            "        // Connection c = ds.getConnection();\n        /* PreparedStatement ps = c.prepareStatement(x); */\n"
            "        String s = \"Connection c = ds.getConnection();\";\n        String t = \"setAutoCommit(false)\";"))
        self.assertEqual(e, [])

    def test_archivo_py_no_hace_nada(self):
        p = TMP / "x.py"
        p.write_text("c = ds.getConnection()\nc.setAutoCommit(False)\n", encoding="utf-8")
        r = qa.Res()
        qa.paso_jdbc(TMP, [p], r)
        self.assertEqual((r.pasos, r.errores, r.avisos, r.no_cubierto), ([], [], [], []))


class TestJdbcEnNivel1(T.Base):
    def test_nivel1_llama_al_paso_y_falla(self):
        r = T.repo({"mod.py": T.MOD_OK, "test_mod.py": T.TEST_OK}, T.QA_BASE)
        T.tocar(r, "src/Repo.java", clase("        Connection c = ds.getConnection();\n        c.commit();"))
        d = qa.nivel1(r, archivos="src/Repo.java", forzar=True)
        self.assertEqual(d["resultado"], "FALLA", d)
        self.assertTrue(any(e["paso"] == "jdbc" and "Repo.java:5" in e["mensaje"] for e in d["errores"]), d["errores"])
        self.assertTrue(any(p.startswith("jdbc: 1 .java, 1 hallazgos") for p in d["pasos"]), d["pasos"])


if __name__ == "__main__":
    unittest.main()
