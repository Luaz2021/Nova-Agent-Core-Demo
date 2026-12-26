"""15/12 (Claude, A2): pruebas de nova_nocturno.py. Proyectos temporales (repos minimos sin git real), comprobadores simulados
(scripts de Python en una carpeta temporal) y NOVA_REALES_PATH a un tmp. Nunca toca el registro real ni lanza escaneres.
Ejecutar: python test_nova_nocturno.py"""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
TMP = Path(tempfile.mkdtemp(prefix="nova_nocturno_"))
os.environ["NOVA_REALES_PATH"] = str(TMP / "reales.json")
os.environ["NOVA_PYTHON"] = sys.executable

import nova_nocturno as nn  # noqa: E402
import nova_reales as nr  # noqa: E402

SIM = TMP / "sim"
SIM.mkdir()
# agy simulado: .cmd -> python fake_agy.py ; modo y % restante por variables de entorno
(SIM / "fake_agy.py").write_text(
    "import os, sys, time\n"
    "m = os.environ.get('FAKE_AGY_MODO', 'ok')\n"
    "assert os.environ.get('NOVA_AGENTE_EXTERNO') == '1'\n"
    "if m == 'tope': time.sleep(30)\n"
    "if m == 'error': print('boom'); sys.exit(2)\n"
    "if m == 'raro': print('nada util'); sys.exit(0)\n"
    "r = os.environ.get('FAKE_AGY_RESTA', '58')\n"
    "print('Gemini Models\\tWeekly Limit Remaining\\t%s%%\\t2026-12-19T22:29:42Z' % r)\n"
    "print('Gemini Models\\tFive Hour Limit Remaining\\t100%\\t2026-12-15T16:02:01Z')\n"
    "print('Claude and GPT models\\tWeekly Limit Remaining\\t100%\\t')\n", encoding="utf-8")
(SIM / "agy.cmd").write_text(('@echo off\r\n"%s" "%s" %%*\r\n' if os.name == "nt" else '#!/bin/sh\nexec "%s" "%s" "$@"\n')
                             % (sys.executable, SIM / "fake_agy.py"), encoding="utf-8")
(SIM / "agy.cmd").chmod(0o755)
os.environ["NOVA_AGY"] = str(SIM / "agy.cmd")


def script(nombre: str, codigo: int, texto: str = "", dormir: float = 0) -> str:
    f = SIM / nombre
    f.write_text(f"import sys, time\ntime.sleep({dormir})\nprint({texto!r})\nsys.exit({codigo})\n", encoding="utf-8")
    return str(f)


def proyecto(base: Path, nombre: str, tamano: str | None) -> Path:
    r = base / nombre
    (r / ".git").mkdir(parents=True)
    (r / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    if tamano:
        (r / "qa.json").write_text(json.dumps({"tamano": tamano}), encoding="utf-8")
    nr.registrar(r, nombre=nombre)
    return r


class Base(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(dir=TMP))
        self.base = self.d / "proy"
        self.base.mkdir()
        self.salida = self.d / "informes"
        os.environ["NOVA_REALES_PATH"] = str(self.d / "reales.json")
        nr._CACHE["mtime"] = None
        self.modo = {"seg": 0, "des": 0, "pro": 0, "dormir": 0}
        # restaurar al terminar lo que se sustituye (evita que se filtre a otros tests, p. ej. con pytest)
        orig = {"comprobadores": nn.comprobadores, "CUOTA_TOPE": nn.CUOTA_TOPE}
        env = {k: os.environ.get(k) for k in ("NOVA_REALES_PATH", "FAKE_AGY_MODO", "FAKE_AGY_RESTA")}
        self.addCleanup(self._restaurar, orig, env)
        nn.comprobadores = self.sim
        nn.CUOTA_TOPE = 60
        os.environ["FAKE_AGY_MODO"] = "ok"
        os.environ["FAKE_AGY_RESTA"] = "58"

    @staticmethod
    def _restaurar(orig, env):
        for k, v in orig.items():
            setattr(nn, k, v)
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        nr._CACHE["mtime"] = None

    def sim(self, raiz, carpeta):
        m = self.modo
        return [("seguridad", [script("seg.py", m["seg"], "SEGURIDAD semgrep: simulada", m["dormir"])]),
                ("despliegue", [script("des.py", m["des"], "OK despliegue simulado")]),
                ("produccion", [script("pro.py", m["pro"], "OK produccion simulada")])]

    def lanzar(self, fecha, tope=30):
        return nn.correr(tope, str(self.salida), str(self.base), fecha)


class Pruebas(Base):
    def test_sin_proyectos_ml(self):
        proyecto(self.base, "chico", "S")
        proyecto(self.base, "sin_decidir", None)
        cod, f, msg = self.lanzar("2026-12-10")
        self.assertEqual(cod, 0)
        self.assertIn("0 proyecto(s)", msg)
        self.assertIn("nada que revisar", f.read_text(encoding="utf-8"))

    def test_lista_solo_ml_sin_informe(self):
        import contextlib
        import io
        m = proyecto(self.base, "medio", "M")
        proyecto(self.base, "chico", "S")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cod = nn.main(["--lista", "--raices", str(self.base)])
        self.assertEqual(cod, 0)
        lineas = buf.getvalue().strip().splitlines()
        self.assertEqual([x.lower() for x in lineas], [f"M\t{m}".lower()])  # el registro guarda rutas en minusculas
        self.assertFalse(self.salida.exists())

    def test_lista_vacia(self):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cod = nn.main(["--lista", "--raices", str(self.base)])
        self.assertEqual(cod, 0)
        self.assertIn("ningun proyecto real M/L", buf.getvalue())

    def test_si_falta_no_repite_el_dia(self):
        import contextlib
        import io
        args = ["--si-falta", "--salida", str(self.salida), "--raices", str(self.base), "--fecha", "2026-12-16"]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(nn.main(args), 0)  # 1a vez: hace el informe
        f = self.salida / "nocturno_2026-12-16.md"
        self.assertTrue(f.exists())
        f.write_text("MARCA\n", encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(nn.main(args), 0)  # 2a vez el mismo dia: no toca nada
        self.assertIn("ya hecho hoy", buf.getvalue())
        self.assertEqual(f.read_text(encoding="utf-8"), "MARCA\n")

    def test_sin_registrados(self):
        cod, f, _ = self.lanzar("2026-12-10")
        self.assertEqual(cod, 0)
        self.assertIn("nada que revisar", f.read_text(encoding="utf-8"))

    def test_m_que_pasa(self):
        proyecto(self.base, "medio", "M")
        proyecto(self.base, "chico", "S")
        cod, f, msg = self.lanzar("2026-12-10")
        t = f.read_text(encoding="utf-8")
        self.assertEqual(cod, 0)
        self.assertIn("1 proyecto(s) M/L", msg)
        for comp in ("seguridad", "despliegue", "produccion"):
            self.assertIn(f"- [medio] {comp}: OK |", t)
        self.assertNotIn("chico", t)
        self.assertNotIn("EMPEORA", t)

    def test_empeora(self):
        proyecto(self.base, "medio", "M")
        self.lanzar("2026-12-10")
        self.modo["des"] = 1
        cod, f, msg = self.lanzar("2026-12-11")
        t = f.read_text(encoding="utf-8")
        self.assertIn("- [medio] despliegue: FALLA |", t)
        self.assertIn("EMPEORA: medio/despliegue (OK -> FALLA)", t)
        self.assertIn("EMPEORA", msg)

    def test_ya_fallaba_no_cuenta_como_empeora(self):
        proyecto(self.base, "medio", "M")
        self.modo["pro"] = 1
        self.lanzar("2026-12-10")
        cod, f, _ = self.lanzar("2026-12-11")
        self.assertNotIn("EMPEORA", f.read_text(encoding="utf-8"))

    def test_se_cuelga(self):
        proyecto(self.base, "medio", "L")
        self.modo["dormir"] = 30
        t0 = time.time()
        cod, f, _ = self.lanzar("2026-12-10", tope=2)
        self.assertLess(time.time() - t0, 20)
        t = f.read_text(encoding="utf-8")
        self.assertIn("- [medio] seguridad: TOPE |", t)
        self.assertIn("- [medio] despliegue: OK |", t)  # los demas siguen
        self.assertEqual(cod, 0)

    def test_tope_empeora(self):
        proyecto(self.base, "medio", "M")
        self.lanzar("2026-12-10")
        self.modo["dormir"] = 30
        _, f, _ = self.lanzar("2026-12-11", tope=2)
        self.assertIn("EMPEORA: medio/seguridad (OK -> TOPE)", f.read_text(encoding="utf-8"))

    def test_seguridad_no_ejecutada(self):
        proyecto(self.base, "medio", "M")
        self.modo["seg"] = 3
        _, f, _ = self.lanzar("2026-12-10")
        self.assertIn("seguridad: NO EJECUTADA |", f.read_text(encoding="utf-8"))

    def test_registro_por_ruta(self):
        r = self.base / "porruta"
        (r / ".git").mkdir(parents=True)
        (r / ".git" / "config").write_text("[core]\n", encoding="utf-8")
        (r / "qa.json").write_text('{"tamano":"M"}', encoding="utf-8")
        nr.registrar(r)
        otra = self.d / "otra_raiz"
        otra.mkdir()
        _, f, _ = nn.correr(30, str(self.salida), str(otra), "2026-12-10")  # no esta en las raices: entra por la ruta
        self.assertIn("[porruta] seguridad", f.read_text(encoding="utf-8"))

    # ---- cuota
    def cuota(self, fecha, resta, modo="ok"):
        os.environ["FAKE_AGY_RESTA"] = str(resta)
        os.environ["FAKE_AGY_MODO"] = modo
        _, f, _ = self.lanzar(fecha)
        return f.read_text(encoding="utf-8")

    def test_cuota_primera_y_gasto(self):
        t = self.cuota("2026-12-10", 80)
        self.assertIn("quedan 80%", t)
        self.assertIn("primera noche", t)
        t = self.cuota("2026-12-11", 70)
        self.assertIn("gasto del dia: 10%", t)
        self.assertNotIn("AVISO DE RITMO", t)
        lin = (self.salida / "cuota.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lin), 2)
        d = json.loads(lin[1])
        self.assertEqual((d["fecha"], d["gemini_semanal"], d["gemini_5h"], d["otros_semanal"]), ("2026-12-11", 70, 100, 100))

    def test_cuota_aviso_ritmo(self):
        self.cuota("2026-12-10", 80)
        t = self.cuota("2026-12-11", 60)
        self.assertIn("gasto del dia: 20%", t)
        self.assertIn("AVISO DE RITMO", t)

    def test_cuota_reinicio_semanal(self):
        self.cuota("2026-12-10", 5)
        self.assertIn("se reinicio", self.cuota("2026-12-11", 100))

    def test_cuota_misma_noche_no_duplica(self):
        self.cuota("2026-12-10", 80)
        self.cuota("2026-12-10", 75)
        self.assertEqual(len((self.salida / "cuota.jsonl").read_text(encoding="utf-8").splitlines()), 1)

    def test_cuota_error_sigue(self):
        proyecto(self.base, "medio", "M")
        t = self.cuota("2026-12-10", 80, "error")
        self.assertIn("Cuota: NO COMPROBADA (agy usage salio con codigo 2)", t)
        self.assertIn("- [medio] seguridad: OK |", t)
        self.assertFalse((self.salida / "cuota.jsonl").exists())

    def test_cuota_formato_raro(self):
        self.assertIn("NO COMPROBADA", self.cuota("2026-12-10", 80, "raro"))

    def test_cuota_tope(self):
        nn.CUOTA_TOPE = 2
        t0 = time.time()
        t = self.cuota("2026-12-10", 80, "tope")
        self.assertLess(time.time() - t0, 20)
        self.assertIn("(tope)", t)

    def test_cuota_agy_ausente(self):
        os.environ["NOVA_AGY"] = str(self.d / "no_existe.exe")
        try:
            _, f, _ = self.lanzar("2026-12-10")
        finally:
            os.environ["NOVA_AGY"] = str(SIM / "agy.cmd")
        self.assertIn("NO COMPROBADA", f.read_text(encoding="utf-8"))


class Produccion(unittest.TestCase):
    """16/12 (Claude, kit de produccion): salud y backup-verificar solo con produccion.json; codigo 3 = NO EJECUTADA."""

    def test_sin_produccion_json_no_anade(self):
        d = Path(tempfile.mkdtemp(prefix="noc_prod_"))
        self.assertEqual(nn.comprobadores_produccion(d), [])
        (d / "produccion.json").write_text("{roto", encoding="utf-8")
        self.assertEqual(nn.comprobadores_produccion(d), [])

    def test_url_y_backup_anaden_salud_y_backup(self):
        d = Path(tempfile.mkdtemp(prefix="noc_prod_"))
        (d / "produccion.json").write_text(json.dumps({"url": "https://x.test", "backup": {"motor": "mariadb"}}), encoding="utf-8")
        cs = nn.comprobadores_produccion(d)
        self.assertEqual([n for n, _ in cs], ["salud", "backup"])
        self.assertTrue(all("--alertar" in a and a[0].endswith("nova_produccion.py") for _, a in cs))
        self.assertIn("salud", [n for n, _ in nn.comprobadores(d, d)])
        (d / "produccion.json").write_text(json.dumps({"url": "https://x.test"}), encoding="utf-8")
        self.assertEqual([n for n, _ in nn.comprobadores_produccion(d)], ["salud"])

    def test_vigilancia_json_anade_vigilar(self):
        """20/12 (T-101): vigilancia.json (sin produccion.json) anade vigilar; codigo 3 = NO EJECUTADA."""
        d = Path(tempfile.mkdtemp(prefix="noc_vig_"))
        self.assertEqual(nn.comprobadores_produccion(d), [])
        (d / "vigilancia.json").write_text(json.dumps({"urls": [{"url": "https://x.test"}]}), encoding="utf-8")
        cs = nn.comprobadores_produccion(d)
        self.assertEqual([n for n, _ in cs], ["vigilar"])
        self.assertTrue(cs[0][1][0].endswith("nova_ciclo_prod.py") and "--alertar" in cs[0][1] and cs[0][1][1] == "vigilar")
        (d / "produccion.json").write_text(json.dumps({"url": "https://x.test"}), encoding="utf-8")
        self.assertEqual([n for n, _ in nn.comprobadores_produccion(d)], ["vigilar", "salud"])
        self.assertEqual(nn.ejecutar("vigilar", [script("v_ok.py", 0, "VIGILANCIA: OK")], 30)[0], "OK")
        r, det = nn.ejecutar("vigilar", [script("v_mal.py", 1, "VIGILANCIA: FALLA")], 30)
        self.assertEqual(r, "FALLA")
        self.assertIn("VIGILANCIA: FALLA", det)
        self.assertEqual(nn.ejecutar("vigilar", [script("v_np.py", 3, "VIGILANCIA: NO PROBADO")], 30)[0], "NO EJECUTADA")

    def test_codigos_de_salud_y_backup(self):
        self.assertEqual(nn.ejecutar("salud", [script("s_ok.py", 0, "SALUD: OK")], 30)[0], "OK")
        r, det = nn.ejecutar("salud", [script("s_mal.py", 1, "SALUD: FALLA")], 30)
        self.assertEqual(r, "FALLA")
        self.assertIn("SALUD: FALLA", det)
        self.assertEqual(nn.ejecutar("backup", [script("b_np.py", 3, "BACKUP: NO PROBADO")], 30)[0], "NO EJECUTADA")


if __name__ == "__main__":
    unittest.main(verbosity=2)
