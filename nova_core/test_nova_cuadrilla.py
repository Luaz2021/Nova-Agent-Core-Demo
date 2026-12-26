import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True  # no dejar __pycache__ en .gemini
sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_cuadrilla as nc  # noqa: E402

TABLA = {"programador": "Gemini Helium (Medium)", "lector": "Gemini Hydrogen (Low)", "tester": "Gemini Hydrogen (Low)",
         "arquitecto": "Gemini Helium (High)"}
BUENO = ("Objetivo: añadir el cálculo de IVA. Archivos: src/iva.py. Cómo se comprueba: pytest test_iva.py. "
         "No toques el resto.")


def inv(perfil, modelo=None, prompt=BUENO):
    a = {"TypeName": perfil, "Role": "x", "Prompt": prompt, "Workspace": "w"}
    if modelo:
        a["Model"] = modelo
    return a


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "tabla.json").write_text(json.dumps(TABLA), encoding="utf-8")
        nc.TABLA, nc.CONFIG = self.dir / "tabla.json", self.dir / "no_hay.json"
        nc._MEMORIA.clear()

    def tearDown(self):
        nc.TABLA = nc.CONFIG = None
        self.tmp.cleanup()


class Gratis(Base):
    """22/12: lo que va a un subagente pasa antes por los modelos gratis, con UNA devolucion por encargo."""

    def setUp(self):
        super().setUp()
        cfg = self.dir / "cfg.json"
        cfg.write_text(json.dumps({"cuadrilla": {"gratis": True}}), encoding="utf-8")
        nc.CONFIG = cfg
        for n, v in (("_router_sirve", True), ("_cupo_gratis", True), ("_ajeno", False)):
            m = mock.patch.object(nc, n, return_value=v)
            setattr(self, n, m.start())
            self.addCleanup(m.stop)
        m = mock.patch.dict(os.environ, {nc.VARIABLE_ESTADO: str(self.dir / "estado.json")})
        m.start()
        self.addCleanup(m.stop)

    def pide(self, a, msg="hazlo"):
        return nc.revisar({"lastUserInput": msg}, "invoke_subagent", a, "c1")[0]

    def test_una_vez_y_luego_pasa(self):
        a = inv("lector", "Gemini Hydrogen (Low)")
        self.assertIn("primero los modelos gratis", self.pide(a))
        self.assertEqual(self.pide(a), "")
        otro = inv("lector", "Gemini Hydrogen (Low)", BUENO.replace("iva", "irpf"))
        self.assertIn("primero los modelos gratis", self.pide(otro))

    def test_un_solo_mensaje_con_lo_que_falta(self):
        m = self.pide(inv("lector"))
        self.assertIn("free_ai_router.py", m)
        self.assertIn("lector va con", m)
        self.assertEqual(self.pide(inv("lector", "Gemini Hydrogen (Low)")), "")

    def test_no_molesta_si_necesita_manos_o_es_delicado(self):
        self.assertEqual(self.pide(inv("programador", "Gemini Helium (Medium)")), "")
        self.assertEqual(self.pide(inv("tester", "Gemini Hydrogen (Low)")), "")
        self.assertEqual(self.pide(inv("arquitecto", "Gemini Helium (High)", BUENO + " Revisa la seguridad del login.")), "")

    def test_front_va_a_escribir(self):
        self.assertIn("--escribir", self.pide(inv("programador", "Gemini Helium (Medium)", BUENO.replace("src/iva.py", "src/iva.css")
                                                  .replace("test_iva.py", "test_iva.css"))))

    def test_sin_cupo_cliente_o_modelo_pedido(self):
        a = inv("lector", "Gemini Hydrogen (Low)")
        self.assertEqual(self.pide(a, "usa hydrogen para esto"), "")
        self._cupo_gratis.return_value = False
        self.assertEqual(self.pide(a), "")
        self._cupo_gratis.return_value, self._ajeno.return_value = True, True
        self.assertEqual(self.pide(a), "")

    def test_apagado(self):
        nc.CONFIG = self.dir / "no_hay.json"
        self.assertEqual(self.pide(inv("lector", "Gemini Hydrogen (Low)")), "")


class Modelo(Base):
    def test_bien_y_mal(self):
        self.assertEqual(nc.freno_modelo("invoke_subagent", inv("programador", "gemini-helium-medium"), ""), "")
        for m in (None, "Gemini Hydrogen (Low)", "Gemini Helium (High)"):
            self.assertEqual(nc.freno_modelo("invoke_subagent", inv("programador", m), "haz el iva"),
                             "programador va con Gemini Helium (Medium); repite la llamada con Model")

    def test_fuera_de_tabla_y_otra_herramienta(self):
        self.assertEqual(nc.freno_modelo("invoke_subagent", inv("flash"), ""), "")
        self.assertEqual(nc.freno_modelo("run_command", inv("programador"), ""), "")

    def test_usuario_nombra_otro(self):
        a = inv("programador", "Gemini 4 Neon (Medium)")
        self.assertEqual(nc.freno_modelo("invoke_subagent", a, "usa Neón para esto"), "")
        for msg in ("no uses neon", "usa helium", "usa neon high"):
            self.assertNotEqual(nc.freno_modelo("invoke_subagent", a, msg), "")

    def test_json_y_lista(self):
        lista = json.dumps([inv("lector", "Gemini Hydrogen (Low)"), inv("programador")])
        self.assertIn("programador va con", nc.freno_modelo("invoke_subagent", {"Subagents": lista}, ""))
        plano = {k: json.dumps(v) for k, v in inv("programador", "Gemini Helium (Medium)").items()}
        self.assertEqual(nc.freno_modelo("invoke_subagent", plano, ""), "")
        self.assertIn("va con", nc.freno_modelo("invoke_subagent", json.dumps(inv("lector")), ""))

    def test_tabla_ausente_o_rota(self):
        nc.TABLA = self.dir / "nada.json"
        self.assertEqual(nc.freno_modelo("invoke_subagent", inv("programador"), ""), "")
        nc.TABLA.write_text("{roto", encoding="utf-8")
        self.assertEqual(nc.freno_modelo("invoke_subagent", inv("programador"), ""), "")
        self.assertEqual(nc.freno_modelo("invoke_subagent", None, None), "")

    def test_peldano_tras_dos_fallos(self):
        nc._importar("nova_escalera")
        import nova_escalera
        pieza = [{"cerrada": False, "fallidas": 2, "archivos": {r"C:\p\src\iva.py" if os.name == "nt" else "/p/src/iva.py"}}]
        with mock.patch.object(nova_escalera, "analizar", return_value=pieza):
            f = lambda m, p=BUENO: nc.freno_modelo("invoke_subagent", inv("programador", m, p), "", "t.jsonl", "c")
            self.assertEqual(f("Gemini Helium (High)"), "")
            self.assertNotEqual(f("Gemini Carbon"), "")
            self.assertNotEqual(f("Gemini Helium (High)", "otra pieza"), "")
        pieza[0]["fallidas"] = 1
        with mock.patch.object(nova_escalera, "analizar", return_value=pieza):
            self.assertNotEqual(nc.freno_modelo("invoke_subagent", inv("programador", "Gemini Helium (High)"), "", "t", "c"), "")


class Encargo(Base):
    def test_completo_e_incompleto(self):
        self.assertEqual(nc.freno_encargo("invoke_subagent", inv("programador"), {}), "")
        m = nc.freno_encargo("invoke_subagent", inv("programador", prompt="Objetivo: arregla iva.py"), {})
        self.assertIn("como se comprueba, que no se toca", m)
        self.assertNotIn("\n", m)

    def test_sinonimos_y_tildes(self):
        p = ("TAREA: validar el NIF. Fichero: nif.js. Verificación: se ejecuta npm test. "
             "Solo puedes tocar ese fichero.")
        self.assertEqual(nc.faltan_encargo("programador", p), [])

    def test_ligeros(self):
        self.assertEqual(nc.faltan_encargo("lector", "Objetivo: buscar el login en la carpeta src"), [])
        self.assertEqual(nc.faltan_encargo("tester", "Tu tarea: ejecutar `npm run e2e`"), [])
        self.assertEqual(nc.faltan_encargo("lector", "mira a ver"), ["objetivo", "archivos o comando"])
        self.assertEqual(nc.freno_encargo("invoke_subagent", inv("otro", prompt="x"), {}), "")

    def test_sin_bucle(self):
        e = {}
        a = inv("programador", prompt="haz algo")
        f = lambda: nc.freno_encargo("invoke_subagent", a, e, "c1")
        self.assertNotEqual(f(), "")
        e = json.loads(json.dumps(e))  # otro proceso del hook
        self.assertEqual(f(), "")
        self.assertEqual(e["cuadrilla_registro"][-1]["tipo"], "encargo_pasa_incompleto")
        self.assertNotEqual(f(), "")  # encargo posterior: se vuelve a mirar

    def test_sin_estado_y_lista(self):
        a = {"Subagents": json.dumps([inv("programador", prompt="x"), inv("tester", prompt="y")])}
        self.assertIn("a tester le falta", nc.freno_encargo("invoke_subagent", a))
        self.assertEqual(nc.freno_encargo("invoke_subagent", a), "")


class Derivar(Base):
    def setUp(self):
        super().setUp()
        (self.dir / "t.jsonl").write_text('{"type":"USER_INPUT"}\n', encoding="utf-8")
        (self.dir / "sub.jsonl").write_text('{"type":"SYSTEM_MESSAGE"}\n', encoding="utf-8")
        self.p = self.dir / "proy"
        self.p.mkdir()
        parche = mock.patch.object(nc, "_codigo_gordo",
                                   lambda r, w: r.lower().startswith(str(self.p).lower()) and r.endswith(".py"))
        parche.start()
        self.addCleanup(parche.stop)
        self.e = {}

    def d(self, msg="haz el iva", t="t.jsonl"):
        return {"transcriptPath": str(self.dir / t), "conversationId": "conv1", "lastUserInput": msg}

    def escribe(self, nombre, lineas=3, modo="bloqueo", **kw):
        a = {"TargetFile": str(self.p / nombre), "CodeContent": "\n".join("x%d" % i for i in range(lineas))}
        return nc.freno_derivar(self.d(**kw), "write_to_file", a, self.e, {"derivar": modo})

    def test_archivos(self):
        self.assertEqual([self.escribe("a.py"), self.escribe("b.py"), self.escribe("a.py")], ["", "", ""])
        self.assertIn("esto es para `programador`: pásale el encargo", self.escribe("c.py"))

    def test_lineas_y_limite_configurable(self):
        self.assertEqual(self.escribe("a.py", 40), "")
        self.assertNotEqual(self.escribe("a.py", 41), "")
        a = {"TargetFile": str(self.p / "z.py"), "CodeContent": "1\n2\n3"}
        self.e = {}
        self.assertNotEqual(nc.freno_derivar(self.d(), "write_to_file", a, self.e,
                                             {"derivar": "bloqueo", "max_lineas": 2}), "")

    def test_mensaje_nuevo_reinicia(self):
        self.escribe("a.py"), self.escribe("b.py")
        self.assertEqual(self.escribe("c.py", msg="otra cosa"), "")

    def test_aviso_por_defecto(self):
        a = {"TargetFile": str(self.p / "a.py"), "CodeContent": "x\n" * 90}
        self.assertEqual(nc.freno_derivar(self.d(), "write_to_file", a, self.e), "")
        self.assertEqual(self.e["cuadrilla_registro"][-1]["tipo"], "derivar_aviso")

    def test_no_aplica(self):
        self.assertEqual(self.escribe("a.py", 99, t="sub.jsonl"), "")
        self.assertEqual(self.escribe("a.py", 99, t="no_existe.jsonl"), "")
        self.assertEqual(self.escribe("notas.md", 99), "")
        self.assertEqual(self.escribe("a.py", 99, modo="no"), "")
        self.assertEqual(nc.freno_derivar(None, "write_to_file", {}, {}), "")
        self.assertEqual(nc.freno_derivar(self.d(), "read_file", {"TargetFile": str(self.p / "a.py")}, {}), "")

    def test_hazlo_tu(self):
        for m in ("hazlo tú", "Hazlo tu mismo", "no, hazlo tú", "haz tú el cambio", "quiero que lo hagas tú",
                  "no delegues", "sin subagentes por favor"):
            self.assertTrue(nc.libera(m), m)
            self.assertEqual(self.escribe("a.py", 99, msg=m), "", m)
        for m in ("no lo hagas tú", "no hazlo tu", "no quiero que lo hagas tú", "haz tu trabajo",
                  "nunca lo hagas tú mismo", "no hace falta que lo hagas tú", "hazlo bien"):
            self.assertFalse(nc.libera(m), m)

    def test_edicion_cuenta_solo_lo_cambiado(self):
        base = "\n".join("l%d" % i for i in range(100))
        (self.p / "a.py").write_text(base, encoding="utf-8")
        a = {"TargetFile": str(self.p / "a.py"), "CodeContent": base.replace("l5\n", "L5\n")}
        self.assertEqual(nc.freno_derivar(self.d(), "write_to_file", a, self.e, {"derivar": "bloqueo"}), "")
        trozos = json.dumps([{"TargetContent": "a\n" * 30, "ReplacementContent": "b\n" * 30}] * 2)
        a = {"TargetFile": str(self.p / "a.py"), "ReplacementChunks": trozos}
        self.assertNotEqual(nc.freno_derivar(self.d(), "multi_replace_file_content", json.dumps(a), self.e,
                                             {"derivar": "bloqueo"}), "")

    def test_run_command(self):
        def cmd(c):
            self.e = {}
            return nc.freno_derivar(self.d(), "run_command", {"CommandLine": c, "Cwd": str(self.p)}, self.e,
                                    {"derivar": "bloqueo"})
        largo = "cat > a.py <<'X'\n" + "y\n" * 50 + "X"
        self.assertNotEqual(cmd(largo), "")
        self.assertNotEqual(cmd('echo 1 > a.py; echo 2 >> b.py; Set-Content -Path c.py -Value 3'), "")
        for c in ("pytest -q a.py b.py c.py", "python -c \"f = lambda x: x\" 2>&1", "echo 1 > salida.log"):
            self.assertEqual(cmd(c), "", c)
        for c in ("Out-File -FilePath x.py", "sed -i 's/a/b/' x.py", "cp y.txt x.py", "tee -a x.py",
                  "python -c \"open('x.py','w')\"", "[IO.File]::WriteAllText('x.py', $t)"):
            self.assertEqual([Path(r).name for r in nc.rutas_de_comando(c, str(self.p))], ["x.py"], c)


class Integracion(Base):
    """Con nova_reales / nova_capas / nova_tamano de verdad (solo lectura)."""

    def test_codigo_gordo(self):
        ruta = str(self.dir / "p" / "a.py")
        nc._importar("nova_tamano")
        import nova_tamano
        with mock.patch.object(nova_tamano, "exige", return_value=True):
            self.assertTrue(nc._codigo_gordo(ruta, [str(self.dir / "p")]))
            self.assertFalse(nc._codigo_gordo(str(self.dir / "p" / "docs" / "a.py"), [str(self.dir / "p")]))
        with mock.patch.object(nova_tamano, "exige", return_value=False):
            self.assertFalse(nc._codigo_gordo(ruta, [str(self.dir / "p")]))


class Informe(Base):
    def test_una_vez(self):
        e = {}
        self.assertEqual(nc.aviso_informe("a" * 2000, e, "s"), "")
        m = nc.aviso_informe("a" * 2001, e, "s")
        self.assertIn("resúmelo", m)
        self.assertNotIn("\n", m)
        self.assertEqual(nc.aviso_informe("a" * 5000, json.loads(json.dumps(e)), "s"), "")
        self.assertNotEqual(nc.aviso_informe("á" * 2001, e, "otra"), "")

    def test_raros(self):
        self.assertEqual(nc.aviso_informe(None), "")
        self.assertEqual(nc.aviso_informe(json.dumps("á" * 500)), "")

    def test_interruptor(self):
        nc.CONFIG = self.dir / "c.json"
        nc.CONFIG.write_text('{"cuadrilla": {"informe": false, "modelo": false, "encargo": false}}', encoding="utf-8")
        self.assertEqual(nc.aviso_informe("a" * 9999, {}), "")
        self.assertEqual(nc.freno_modelo("invoke_subagent", inv("programador"), ""), "")
        self.assertEqual(nc.freno_encargo("invoke_subagent", inv("programador", prompt="x"), {}), "")
        nc.CONFIG.write_text('{"cuadrilla": {"activo": false}}', encoding="utf-8")
        self.assertEqual(nc.configuracion()["derivar"], "no")
        self.assertEqual(nc.aviso_informe("a" * 9999, {}), "")


HIJO = """
import json, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import nova_cuadrilla as nc
nc.TABLA = nc.CONFIG = Path(sys.argv[2]) / "no_hay.json"
while not (Path(sys.argv[2]) / "ya").exists():
    time.sleep(0.005)
datos = {"transcriptPath": str(Path(sys.argv[2]) / "sub.jsonl")}
r = [nc.revisar(datos, "send_message", {"Message": "a" * 3000}, "c" + sys.argv[3]) for _ in range(6)]
print(json.dumps([bool(r[0][0]), sum(len(n) for _, n in r)]))
"""


class Revisar(Base):
    def setUp(self):
        super().setUp()
        self.f = self.dir / "estado.json"
        parche = mock.patch.dict(os.environ, {"NOVA_CUADRILLA_ESTADO": str(self.f)})
        parche.start()
        self.addCleanup(parche.stop)
        (self.dir / "t.jsonl").write_text('{"type":"USER_INPUT"}\n', encoding="utf-8")
        (self.dir / "sub.jsonl").write_text('{"type":"SYSTEM_MESSAGE"}\n', encoding="utf-8")
        self.datos = {"transcriptPath": str(self.dir / "t.jsonl"), "lastUserInput": "haz el iva"}

    def enc(self, archivo, modelo="Gemini Helium (Medium)", perfil="programador"):
        p = f"Objetivo: iva. Archivos: {archivo}. Comprueba con pytest. No toques config.py."
        return nc.revisar(self.datos, "invoke_subagent", inv(perfil, modelo, p), "c1")

    def test_subida_tras_dos_con_archivo_comun(self):
        alto = "Gemini Helium (High)"
        self.assertIn("va con", self.enc("src/iva.py", alto)[0])
        self.assertEqual(self.enc("src/iva.py")[0], "")
        self.assertIn("va con", self.enc("src/iva.py", alto)[0])  # con uno solo no basta
        self.assertEqual(self.enc("src/iva.py, src/b.py")[0], "")
        motivo, notas = self.enc("iva.py", alto)
        self.assertEqual((motivo, notas[0]["tipo"]), ("", "peldano_repetido"))
        self.assertIn("va con", self.enc("src/iva.py", "Gemini Neon (Medium)")[0])  # no dos peldanos

    def test_piezas_distintas_no_cuentan(self):
        for a in ("a.py", "b.py", "otra/a.py"):
            self.assertEqual(self.enc("x/" + a if a == "a.py" else a)[0], "")
        self.assertIn("va con", self.enc("c.py", "Gemini Helium (High)")[0])
        self.assertIn("va con", self.enc("config.py", "Gemini Helium (High)")[0])  # solo salia en "no toques"

    def test_denegado_y_otro_perfil_no_suman(self):
        self.enc("a.py", "Gemini Carbon"), self.enc("a.py", "Gemini Carbon")
        self.enc("a.py", "Gemini Helium (High)", "arquitecto"), self.enc("a.py", "Gemini Helium (High)", "arquitecto")
        self.assertIn("va con", self.enc("a.py", "Gemini Helium (High)")[0])

    def test_sin_cambios_no_toca_el_archivo(self):
        leer = ("run_command", {"CommandLine": "pytest -q"})
        self.assertEqual(nc.revisar(self.datos, *leer, "c1"), ("", []))
        self.assertFalse(self.f.exists())
        self.enc("a.py")
        os.utime(self.f, (1000, 1000))
        nc.revisar(self.datos, *leer, "c1")
        nc.revisar(self.datos, "invoke_subagent", inv("flash"), "c1")
        nc.revisar(self.datos, "send_message", {"Message": "corto"}, "c1")
        self.assertEqual(self.f.stat().st_mtime, 1000)

    def test_candado_ocupado_no_bloquea(self):
        candado = Path(str(self.f) + ".candado")
        candado.write_text("")
        with mock.patch.object(nc, "ESPERA_CANDADO", 0.05):
            self.assertEqual(self.enc("a.py", None), ("", []))
        os.utime(candado, (1000, 1000))  # candado abandonado
        self.assertIn("va con", self.enc("a.py", None)[0])
        self.assertFalse(candado.exists())

    def test_poda_y_json_roto(self):
        self.f.write_text("{roto", encoding="utf-8")
        self.enc("a.py")
        d = json.loads(self.f.read_text(encoding="utf-8"))
        d["_t"]["vieja"] = 1
        d["cuadrilla_peldano:vieja"] = {"programador": [["a.py"]]}
        self.f.write_text(json.dumps(d), encoding="utf-8")
        self.enc("b.py")
        d = json.loads(self.f.read_text(encoding="utf-8"))
        self.assertNotIn("cuadrilla_peldano:vieja", d)
        self.assertEqual(list(d["_t"]), ["c1"])

    def test_ocho_procesos_a_la_vez(self):
        aqui = str(Path(__file__).resolve().parent)
        hijos = [subprocess.Popen([sys.executable, "-B", "-c", HIJO, aqui, str(self.dir), str(i)],
                                  stdout=subprocess.PIPE, text=True) for i in range(8)]
        time.sleep(0.8)
        (self.dir / "ya").write_text("")
        salidas = [json.loads(h.communicate(timeout=60)[0]) for h in hijos]
        self.assertEqual(salidas, [[True, 5]] * 8)
        d = json.loads(self.f.read_text(encoding="utf-8"))
        self.assertEqual(len(d["cuadrilla_registro"]), 40)
        self.assertEqual(sum(k.startswith("cuadrilla_informe:") for k in d), 8)
        self.assertEqual(sorted(p.name for p in self.dir.glob("estado.json*")), ["estado.json"])

    def test_tiempo_medio(self):
        def medir(fn, n=200):
            t = time.perf_counter()
            for i in range(n):
                fn(i)
            return (time.perf_counter() - t) * 1000 / n
        con = medir(lambda i: self.enc(f"m{i}.py"))
        sin = medir(lambda i: nc.revisar(self.datos, "read_file", {}, "c1"))
        print(f"\nrevisar: {con:.2f} ms escribiendo estado, {sin:.3f} ms sin nada que decir")
        self.assertLess(con, 100)


if __name__ == "__main__":
    unittest.main()
