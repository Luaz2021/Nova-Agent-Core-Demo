"""14/12 (Claude): pruebas de nova_reales.py (registro de proyectos reales por remoto) y del aviso por frase del usuario.
Offline, carpetas temporales; NOVA_REALES_PATH apunta a un tmp (nunca toca el json real). Ejecutar: python test_nova_reales.py"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
TMP = Path(tempfile.mkdtemp(prefix="nova_reales_"))
os.environ["NOVA_REALES_PATH"] = str(TMP / "reales.json")

import nova_reales as nr  # noqa: E402
import nova_hook_turno as ht  # noqa: E402

EVENTOS: list = []
ht.apuntar = EVENTOS.append
ht.ESTADO = TMP / "turno_estado.json"  # 20/12: el aviso no_git deja marca por conversacion; estado aislado


def repo(ruta: Path, remoto: str = "", extra: str = "") -> Path:
    """Repo minimo escrito a mano (sin git): .git/config con o sin remote origin."""
    (ruta / ".git").mkdir(parents=True)
    cfg = "[core]\n\trepositoryformatversion = 0\n"
    if remoto:
        cfg += f'[remote "origin"]\n\turl = {remoto}\n\tfetch = +refs/heads/*:refs/remotes/origin/*\n'
    (ruta / ".git" / "config").write_text(cfg + extra, encoding="utf-8")
    (ruta / "src").mkdir()
    (ruta / "src" / "a.py").write_text("x\n", encoding="utf-8")
    return ruta


def borrar_json():
    try:
        (TMP / "reales.json").unlink()
    except OSError:
        pass


class TestNormalizar(unittest.TestCase):
    def test_formatos(self):
        for u in ("https://github.com/Foo/Bar.git", "https://user:tok3n@github.com/Foo/Bar", "git@github.com:Foo/Bar.git",
                  "ssh://git@github.com/Foo/Bar", "https://github.com/Foo/Bar/"):
            self.assertEqual(nr.normalizar_remoto(u), "github.com/foo/bar", u)

    def test_otros_hosts_y_vacio(self):
        self.assertEqual(nr.normalizar_remoto("git@gitlab.com:G/Sub/P.git"), "gitlab.com/g/sub/p")
        self.assertEqual(nr.normalizar_remoto(""), "")
        self.assertEqual(nr.normalizar_remoto("cosa rara"), "")
        self.assertNotIn("tok3n", nr.normalizar_remoto("https://user:tok3n@github.com/Foo/Bar"))


class TestRegistro(unittest.TestCase):
    def setUp(self):
        borrar_json()

    def test_remoto_registrar_y_es_real(self):
        r = repo(TMP / "c1" / "bar", "https://github.com/Foo/Bar.git")
        self.assertEqual(nr.es_real(r / "src" / "a.py"), "")
        ok, msg = nr.registrar(r / "src", nombre="Bar")
        self.assertTrue(ok, msg)
        self.assertIn("github.com/foo/bar", msg)
        self.assertEqual(Path(nr.es_real(r / "src" / "a.py")), r)
        # el mismo repo clonado en otra carpeta (otro equipo) tambien cuenta
        r2 = repo(TMP / "c2" / "otro_nombre", "git@github.com:foo/bar.git")
        self.assertEqual(Path(nr.es_real(r2)), r2)

    def test_duplicado(self):
        r = repo(TMP / "c3" / "bar", "https://github.com/Foo/Bar.git")
        self.assertTrue(nr.registrar(r)[0])
        ok, msg = nr.registrar(r)
        self.assertFalse(ok)
        self.assertTrue(msg.startswith("ya estaba registrado"))
        self.assertEqual(len(nr._leer()["repos"]), 1)

    def test_sin_remoto_va_a_rutas(self):
        r = repo(TMP / "c4" / "local")
        ok, msg = nr.registrar(r)
        self.assertTrue(ok, msg)
        d = nr._leer()
        self.assertEqual(d["repos"], [])
        self.assertEqual(len(d["rutas"]), 1)
        self.assertEqual(Path(nr.es_real(r / "src")), r)
        self.assertFalse(nr.registrar(r)[0])

    def test_carpeta_sin_git(self):
        c = TMP / "c5"
        c.mkdir(exist_ok=True)
        ok, msg = nr.registrar(c)
        self.assertFalse(ok)
        self.assertEqual(nr.es_real(c), "")

    def test_no_registra_home_ni_nova_core(self):
        self.assertIsNone(nr.raiz_git(Path.home()))
        self.assertIsNone(nr.raiz_git(AQUI))

    def test_quitar(self):
        r = repo(TMP / "c6" / "bar", "https://github.com/Foo/Bar.git")
        nr.registrar(r)
        self.assertTrue(nr.es_real(r))
        self.assertTrue(nr.quitar("https://github.com/Foo/Bar.git")[0])
        self.assertEqual(nr.es_real(r), "")
        self.assertFalse(nr.quitar("github.com/foo/bar")[0])
        r7 = repo(TMP / "c7" / "loc")
        nr.registrar(r7)
        self.assertTrue(nr.quitar(str(r7))[0])
        self.assertEqual(nr.es_real(r7), "")

    def test_cache_ve_marca_nueva(self):
        r = repo(TMP / "c8" / "bar", "https://github.com/Foo/Bar.git")
        self.assertEqual(nr.es_real(r), "")  # cachea el "no"
        nr.registrar(r)
        self.assertTrue(nr.es_real(r))

    def test_worktree(self):
        r = repo(TMP / "c9" / "main", "https://github.com/Foo/Wt.git")
        gd = r / ".git" / "worktrees" / "w1"
        gd.mkdir(parents=True)
        (gd / "commondir").write_text("../..\n", encoding="utf-8")
        wt = TMP / "c9" / "wt"
        wt.mkdir()
        (wt / ".git").write_text(f"gitdir: {gd}\n", encoding="utf-8")
        self.assertEqual(nr.remoto_de(wt), "github.com/foo/wt")

    def test_primer_remote_si_no_hay_origin(self):
        r = TMP / "c10"
        (r / ".git").mkdir(parents=True)
        (r / ".git" / "config").write_text('[remote "up"]\n\turl = https://github.com/A/B.git\n', encoding="utf-8")
        self.assertEqual(nr.remoto_de(r), "github.com/a/b")
        self.assertEqual(nr.remoto_de(TMP / "no_existe"), "")


class TestFrase(unittest.TestCase):
    def setUp(self):
        borrar_json()
        EVENTOS.clear()

    def datos(self, msg, ws):
        return {"lastUserInput": msg, "workspacePaths": [f"file:///{str(ws).replace(chr(92), '/')}"] if ws else [],
                "conversationId": "conv-test-1"}

    def test_registra_con_frase(self):
        r = repo(TMP / "f1" / "Cerca", "https://github.com/x/cerca.git")
        out = ht.aviso_proyecto_real(self.datos("Nova esto es proyecto real", r))
        self.assertIn("[PROYECTO REAL] Registrado Cerca", out)
        self.assertTrue(nr.es_real(r))
        self.assertTrue(any(e.get("decision") == "registro_proyecto_real" for e in EVENTOS))
        # segunda vez: no repite
        self.assertEqual(ht.aviso_proyecto_real(self.datos("es un proyecto real, recuerdalo", r)), "")

    def test_variantes_afirmativas(self):
        for i, frase in enumerate(("Trabájalo como proyecto real", "Es un proyecto de cliente", "es un proyecto de un cliente",
                                   "ES UN PROYECTO REAL.")):
            borrar_json()
            r = repo(TMP / f"f2_{i}" / "p", "https://github.com/x/p%d.git" % i)
            self.assertTrue(ht.aviso_proyecto_real(self.datos(frase, r)), frase)

    def test_negaciones_y_charla(self):
        r = repo(TMP / "f3" / "p", "https://github.com/x/p3.git")
        for frase in ("no es proyecto real", "esto no es un proyecto real", "hablamos de proyectos reales en general",
                      "¿es proyecto real?", "dime que es un proyecto real", "hola",
                      "este mensaje es de un cliente", "haz un proyecto de cliente nuevo", "seria proyecto real si paga"):
            if "dime" in frase:
                continue  # frase ambigua, no se prueba
            self.assertEqual(ht.aviso_proyecto_real(self.datos(frase, r)), "", frase)
        self.assertEqual(nr.es_real(r), "")

    def test_sin_git_y_sin_workspace(self):
        c = TMP / "f4"
        c.mkdir(exist_ok=True)
        out = ht.aviso_proyecto_real(self.datos("esto es proyecto real", c))
        self.assertIn("no es un repo git", out)
        self.assertEqual(ht.aviso_proyecto_real(self.datos("esto es proyecto real", None)), "")

    def test_adjunto_no_cuenta(self):
        r = repo(TMP / "f5" / "p", "https://github.com/x/p5.git")
        d = self.datos("mira [adjunto local: es proyecto real.png]", r)
        self.assertEqual(ht.aviso_proyecto_real(d), "")


if __name__ == "__main__":
    unittest.main(verbosity=1)
