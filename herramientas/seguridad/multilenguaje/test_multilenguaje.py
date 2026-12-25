"""test_multilenguaje.py - pruebas del arnes multilenguaje. Ejecutar: python test_multilenguaje.py

Genera las trampas (malo/limpio) en una carpeta temporal y comprueba detector, reglas propias, orquestador (API y CLI),
excepciones, lista de FALTA y kit_proyecto. Los tests con herramientas externas (semgrep, gitleaks) se saltan si no estan
instaladas y NUNCA usan red (semgrep solo con reglas locales: NOVA_SEMGREP_SOLO_LOCAL=1).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(AQUI / "trampas"))
os.environ["NOVA_SEMGREP_SOLO_LOCAL"] = "1"

import comun  # noqa: E402
import detector_stack  # noqa: E402
import generar_trampas as gt  # noqa: E402
import herramientas_stack as hs  # noqa: E402
import orquestador_seguridad as oq  # noqa: E402

ORQ = AQUI / "orquestador_seguridad.py"
STACKS_ESPERADOS = {"node": {"node"}, "electron": {"node", "electron"}, "expo": {"expo", "react-native", "node"}, "flet": {"python", "flet", "pyinstaller"},
                    "go": {"go"}, "rust": {"rust"}, "java": {"java-maven"}, "dotnet": {"dotnet"}, "android": {"android", "java-gradle"}}
SEMGREP = comun.buscar_exe("semgrep")
GITLEAKS = comun.buscar_exe("gitleaks")


class Base(unittest.TestCase):
    tmp: Path

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="nova_ml_"))
        cls.esperado = {}
        for n, (malo, limpio) in gt.TRAMPAS.items():
            cls.esperado[n] = malo(cls.tmp / f"{n}_malo")
            limpio(cls.tmp / f"{n}_limpio")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def rev(self, nombre: str):
        return oq.revisar(self.tmp / nombre, externas=False, escribir_informe=False)

    def cli(self, carpeta, *extra):
        informe = self.tmp / "informes" / f"{Path(carpeta).name}.md"
        p = subprocess.run([sys.executable, str(ORQ), str(carpeta), "--informe", str(informe), *extra], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=dict(os.environ, NOVA_SEMGREP_SOLO_LOCAL="1", PYTHONIOENCODING="cp1252"))
        return p.returncode, p.stdout, informe


class TestComun(unittest.TestCase):
    def test_blanquear_comentarios_y_cadenas(self):
        js = 'const u = "http://a.b/c"; // eval(x)\n/* exec(y) */ let z = 1;\n'
        r = comun.blanquear(js, ".js")
        self.assertNotIn("eval", r)
        self.assertNotIn("exec", r)
        self.assertIn("http://a.b/c", r)
        self.assertEqual(r.count("\n"), js.count("\n"))

    def test_blanquear_python_docstring_y_hash(self):
        py = '"""doc eval(x)"""\nx = "a # no comentario"  # eval(y)\n'
        r = comun.blanquear(py, ".py")
        self.assertNotIn("eval", r)
        self.assertIn("a # no comentario", r)

    def test_llamada_y_args(self):
        t = 'f(a, g(b, "x,)"), [1, 2])'
        self.assertEqual(comun.args_nivel0(comun.llamada(t, 1)), ["a", 'g(b, "x,)")', "[1, 2]"])

    def test_es_literal(self):
        self.assertTrue(comun.es_literal('"abc"'))
        self.assertFalse(comun.es_literal("`a ${x}`"))
        self.assertFalse(comun.es_literal('"a" + x'))


class TestDetector(Base):
    def test_detecta_cada_stack(self):
        for n, esperado in STACKS_ESPERADOS.items():
            r = detector_stack.detectar(self.tmp / f"{n}_malo")
            self.assertTrue(esperado <= set(r["stacks"]), f"{n}: esperaba {esperado}, detectado {r['stacks']}")
            self.assertTrue(all(r["evidencias"][s] for s in r["stacks"]))

    def test_ignora_dependencias(self):
        c = self.tmp / "con_node_modules"
        gt._w(c, "node_modules/x/package.json", '{"dependencies":{"electron":"1"}}')
        gt._w(c, "vendor/composer.json", "{}")
        gt._w(c, "target/Cargo.toml", "")
        self.assertEqual(detector_stack.detectar(c)["stacks"], [])

    def test_otros_stacks_por_archivo(self):
        c = self.tmp / "varios"
        gt._w(c, "composer.json", '{"require":{"laravel/framework":"^11"}}')
        gt._w(c, "Dockerfile", "FROM scratch\n")
        gt._w(c, "src-tauri/tauri.conf.json", "{}")
        gt._w(c, "src/Main.kt", "fun main() {}\n")
        gt._w(c, "build.gradle.kts", "plugins { kotlin(\"jvm\") }\n")
        s = set(detector_stack.detectar(c)["stacks"])
        self.assertTrue({"php", "laravel", "docker", "tauri", "kotlin", "java-gradle"} <= s, s)

    def test_cli_json(self):
        p = subprocess.run([sys.executable, str(AQUI / "detector_stack.py"), str(self.tmp / "go_malo"), "--json"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(json.loads(p.stdout)["stacks"], ["go"])


class TestReglas(Base):
    def test_malo_caza_cada_regla_con_su_grado(self):
        for n in gt.TRAMPAS:
            r = self.rev(f"{n}_malo")
            for regla, grado in self.esperado[n].items():
                grados = {h.grado for h in r.hallazgos if h.regla == regla}
                self.assertIn(grado, grados, f"{n}: {regla} deberia dar {grado}; hay {sorted(grados)}")

    def test_limpio_sin_bloquea_ni_avisa(self):
        for n in gt.TRAMPAS:
            r = self.rev(f"{n}_limpio")
            malos = [(h.regla, h.archivo, h.linea) for h in r.hallazgos if h.grado in ("BLOQUEA", "AVISA")]
            self.assertEqual(malos, [], f"{n}_limpio no deberia tener hallazgos propios")

    def test_hallazgos_con_archivo_y_linea_sin_duplicados(self):
        r = self.rev("node_malo")
        claves = [(h.regla, h.archivo, h.linea) for h in r.hallazgos]
        self.assertEqual(len(claves), len(set(claves)))
        for h in r.hallazgos:
            self.assertTrue(h.archivo and h.linea >= 1)

    def test_tests_y_dependencias_excluidos(self):
        c = self.tmp / "excluidos"
        base = 'const {exec} = require("child_process");\nexec(`ls ${process.argv[2]}`);\n'
        gt._w(c, "package.json", '{"name":"x"}')
        gt._w(c, "package-lock.json", "{}")
        gt._w(c, "tests/a.js", base)
        gt._w(c, "src/a.test.js", base)
        gt._w(c, "src/b.spec.ts", base)
        gt._w(c, "node_modules/dep/index.js", base)
        gt._w(c, "dist/app.js", base)
        r = oq.revisar(c, externas=False, escribir_informe=False)
        self.assertEqual([h for h in r.hallazgos if h.grado != "NOTA"], [])
        gt._w(c, "src/real.js", base)
        r = oq.revisar(c, externas=False, escribir_informe=False)
        self.assertEqual([h.archivo for h in r.hallazgos if h.regla == "NODE_EXEC_SHELL"], ["src/real.js"])

    def test_tauri_csp_nula(self):
        c = self.tmp / "tauri"
        gt._w(c, "src-tauri/tauri.conf.json", '{"app":{"security":{"csp":null}}}')
        r = oq.revisar(c, externas=False, escribir_informe=False)
        self.assertIn(("TAURI_CSP_NULA", "AVISA"), {(h.regla, h.grado) for h in r.hallazgos})
        gt._w(c, "src-tauri/tauri.conf.json", '{"app":{"security":{"csp":"default-src \'self\'"}}}')
        r = oq.revisar(c, externas=False, escribir_informe=False)
        self.assertNotIn("TAURI_CSP_NULA", {h.regla for h in r.hallazgos})

    def test_kotlin_y_cors_abierto_solo_origen(self):
        c = self.tmp / "kotlin"
        gt._w(c, "build.gradle.kts", 'plugins { kotlin("jvm") }\n')
        gt._w(c, "src/Main.kt", 'fun a(s: java.sql.Statement, n: String) { s.executeQuery("SELECT * FROM t WHERE n = \'" + n + "\'") }\n'
                                'fun b(c: String) { Runtime.getRuntime().exec(c) }\n')
        r = oq.revisar(c, externas=False, escribir_informe=False)
        reglas = {h.regla for h in r.hallazgos}
        self.assertTrue({"KOTLIN_SQL_CONCATENADO", "KOTLIN_EXEC"} <= reglas, reglas)

    def test_lockfile_python_sin_fijar_y_poetry(self):
        c = self.tmp / "py_lock"
        gt._w(c, "requirements.txt", "requests>=2\n")
        gt._w(c, "pyproject.toml", "[tool.poetry]\nname='x'\n")
        r = oq.revisar(c, externas=False, escribir_informe=False)
        self.assertEqual({h.archivo for h in r.hallazgos if h.regla == "LOCKFILE_FALTA" and h.grado == "AVISA"}, {"requirements.txt", "pyproject.toml"})

    def test_secretos_no_se_muestran(self):
        valores = [gt.falso(t) for t in ("jwt", "expo", "env", "app", "flet")]
        for n in ("node", "expo", "flet"):
            codigo, salida, informe = self.cli(self.tmp / f"{n}_malo", "--sin-externas")
            texto = salida + informe.read_text(encoding="utf-8")
            for v in valores:
                self.assertNotIn(v, texto, f"{n}: aparece un secreto en la salida o el informe")
        r = self.rev("node_malo")
        self.assertTrue(any(h.regla == "NODE_SECRETO_HARDCODEADO" for h in r.hallazgos))


class TestOrquestador(Base):
    def test_salida_literal_y_codigo_malo(self):
        codigo, out, informe = self.cli(self.tmp / "node_malo", "--sin-externas")
        self.assertEqual(codigo, 1)
        self.assertRegex(out, r"(?m)^Revision de node_malo: BLOQUEA \d+ \| AVISA \d+ \| NOTA \d+ \| excepciones \d+$")
        self.assertRegex(out, r"(?m)^  \[BLOQUEA\] NODE_EXEC_SHELL server\.js:\d+ ")
        self.assertRegex(out, r"(?m)^  \[AVISA\] NODE_XSS public/app\.js:\d+ ")
        self.assertRegex(out, r"(?m)^Stack: node$")
        self.assertRegex(out, r"(?m)^Herramientas: .*semgrep = ")
        self.assertRegex(out, r"(?m)^Informe: ")
        self.assertIn("Resultado: NO ENTREGAR (hay BLOQUEA)", out)
        self.assertTrue(informe.is_file())
        self.assertNotIn("[NOTA]", out)  # las NOTA solo se cuentan

    def test_codigo_limpio_y_resultado(self):
        for n in gt.TRAMPAS:
            codigo, out, _ = self.cli(self.tmp / f"{n}_limpio", "--sin-externas")
            self.assertEqual(codigo, 0, f"{n}_limpio: {out}")
            self.assertIn("Resultado: sin bloqueos", out)
            self.assertIn("Revision de ", out)
            self.assertIn("Herramientas:", out)

    def test_malo_da_1_en_todos_los_stacks(self):
        for n in gt.TRAMPAS:
            codigo, out, _ = self.cli(self.tmp / f"{n}_malo", "--sin-externas")
            if any(g == "BLOQUEA" for g in self.esperado[n].values()):
                self.assertEqual(codigo, 1, f"{n}_malo: {out}")

    def test_carpeta_inexistente_codigo_2(self):
        codigo, out, _ = self.cli(self.tmp / "no_existe")
        self.assertEqual(codigo, 2)

    def test_codigo_3_si_error_de_herramienta(self):
        r = oq.Revision(self.tmp)
        r.herramientas = [("osv-scanner", "ERROR: sin red")]
        self.assertEqual(r.codigo(), 3)
        r.hallazgos.append(comun.Hallazgo("X", "BLOQUEA", "a", 1, "m"))
        self.assertEqual(r.codigo(), 1)

    def test_json(self):
        codigo, out, _ = self.cli(self.tmp / "go_malo", "--sin-externas", "--json")
        d = json.loads(out)
        self.assertEqual(codigo, 1)
        self.assertEqual(d["stacks"], ["go"])
        self.assertTrue(any(h["regla"] == "GO_TLS_INSEGURO" for h in d["hallazgos"]))
        self.assertTrue(any(f["herramienta"] == "gosec" for f in d["faltan"]) or hs.buscar_exe("gosec"))

    def test_solo_stack(self):
        r = oq.revisar(self.tmp / "electron_malo", externas=False, solo_stack=["node"], escribir_informe=False)
        self.assertEqual(r.stacks, ["node"])
        self.assertFalse(any(h.regla.startswith("ELECTRON") for h in r.hallazgos))

    def test_informe_en_pruebas_si_existe_y_si_no_en_temp(self):
        c = self.tmp / "con_pruebas"
        gt.generar_go_limpio(c)
        (c / "2_versiones" / "pruebas").mkdir(parents=True)
        r = oq.revisar(c, externas=False)
        self.assertEqual(r.informe, c.resolve() / "2_versiones" / "pruebas" / comun.INFORME_NOMBRE)
        r2 = oq.revisar(self.tmp / "go_limpio", externas=False)
        self.assertEqual(r2.informe.parent.name, "nova_multilenguaje")
        self.assertFalse(list((self.tmp / "go_limpio").glob("*.md")))
        r2.informe.unlink()

    def test_excepciones(self):
        c = self.tmp / "exc"
        shutil.copytree(self.tmp / "go_malo", c)
        antes = oq.revisar(c, externas=False, escribir_informe=False)
        (c / ".revisor_excepciones").write_text("GO_TLS_INSEGURO main.go # cliente de pruebas interno, red cerrada\n"
                                                "GO_EXEC_SHELL main.go # ok\n", encoding="utf-8")
        d = oq.revisar(c, externas=False, escribir_informe=False)
        self.assertEqual(d.n("BLOQUEA"), antes.n("BLOQUEA") - 1)
        self.assertEqual([h.regla for h in d.excepciones], ["GO_TLS_INSEGURO"])
        self.assertTrue(any(h.regla == "GO_EXEC_SHELL" for h in d.hallazgos), "motivo corto: la excepcion se ignora")
        self.assertTrue(any(h.regla == "EXCEPCION_SIN_MOTIVO" for h in d.hallazgos))
        codigo, out, _ = self.cli(c, "--sin-externas")
        self.assertRegex(out, r"excepciones 1")

    def test_faltan_lista_herramientas_no_instaladas_con_comando(self):
        codigo, out, _ = self.cli(self.tmp / "go_malo", "--sin-externas")
        linea = next((x for x in out.splitlines() if x.startswith("Faltan:")), "")
        plan = hs.planificar(comun.Proyecto(self.tmp / "go_malo"), {"go"})
        sin_exe = [h for h, exe, motivo in plan if not exe and not motivo]
        self.assertTrue(sin_exe)
        for h in sin_exe:
            self.assertIn(f"{h.nombre} (instalar con: {h.instalar}", linea)
        if not comun.buscar_exe("gosec"):
            self.assertIn("gosec (instalar con: winget install GoLang.Go --scope user; luego: go install github.com/securego/gosec/v2/cmd/gosec@latest)", linea)

    def test_estados_de_herramientas(self):
        r = self.rev("node_malo")
        est = dict(r.herramientas)
        self.assertTrue(est["gosec"].startswith(("SIN REVISAR", "NO APLICA", "NO INSTALADO")))
        self.assertTrue(est["npm-audit"].startswith("NO APLICA"))  # node_malo no tiene package-lock.json
        self.assertTrue(est["semgrep"].startswith(("SIN REVISAR", "NO APLICA", "NO INSTALADO")))  # externas=False
        self.assertTrue(all(e.split(":")[0] in ("OK", "HALLAZGOS", "NO INSTALADO", "PARCIAL", "ERROR", "SIN REVISAR", "NO APLICA") for e in est.values()))


@unittest.skipUnless(SEMGREP, "semgrep no esta instalado")
class TestSemgrepLocal(Base):
    def test_reglas_locales_cazan_en_trampas(self):
        esperado = {"go": "GO_TLS_INSEGURO", "java": "JAVA_EXEC", "dotnet": "CS_BINARYFORMATTER", "node": "NODE_EVAL_DINAMICO", "flet": "PY_TLS_DESACTIVADO"}
        for n, regla in esperado.items():
            p = comun.Proyecto(self.tmp / f"{n}_malo")
            estado, hall = hs._semgrep(SEMGREP, p, set(detector_stack.detectar(p.carpeta)["stacks"]))
            self.assertTrue(estado.startswith("PARCIAL"), f"{n}: {estado}")
            self.assertIn("solo reglas locales", estado)
            self.assertIn(regla, {h.regla for h in hall if h.mensaje.startswith("[semgrep]")}, f"{n}: semgrep no cazo {regla}: {estado}")

    def test_limpios_no_dan_bloquea_en_semgrep(self):
        for n in ("go", "java", "dotnet", "node", "flet"):
            p = comun.Proyecto(self.tmp / f"{n}_limpio")
            estado, hall = hs._semgrep(SEMGREP, p, set(detector_stack.detectar(p.carpeta)["stacks"]))
            self.assertFalse(estado.startswith("ERROR"), estado)
            self.assertEqual([h.regla for h in hall if h.grado == "BLOQUEA"], [], n)

    def test_orquestador_completo_en_go(self):
        r = oq.revisar(self.tmp / "go_malo", externas=True, escribir_informe=False)
        self.assertTrue(dict(r.herramientas)["semgrep"].startswith("PARCIAL"))
        self.assertEqual(r.codigo(), 1)

    def test_yml_valido_y_pruebas_anotadas(self):
        yml = AQUI / "semgrep" / "multilenguaje.yml"
        tmp = hs._tmp_sin_espacios()
        env = dict(os.environ, TEMP=str(tmp), TMP=str(tmp), PYTHONIOENCODING="utf-8")
        rc, out, err = comun.ejecutar([SEMGREP, "--validate", "--config", str(yml), "--metrics", "off"], timeout=180, env=env)
        self.assertEqual(rc, 0, out + err)
        # semgrep --test solo admite un archivo de prueba por llamada (el directorio falla en esta version)
        pruebas = sorted((AQUI / "semgrep" / "pruebas").glob("multilenguaje.*"))
        self.assertGreaterEqual(len(pruebas), 7)
        for f in pruebas:
            rc, out, err = comun.ejecutar([SEMGREP, "--test", "--config", str(yml), "--metrics", "off", str(f)], timeout=300, env=env)
            self.assertEqual(rc, 0, f"{f.name}: {out}{err}")
            self.assertIn("All tests passed", out + err, f.name)


@unittest.skipUnless(GITLEAKS, "gitleaks no esta instalado")
class TestGitleaks(Base):
    def test_secreto_falso_bloquea_sin_mostrarlo(self):
        c = self.tmp / "con_secreto"
        gt.generar_con_secreto_falso(c)
        p = comun.Proyecto(c)
        estado, hall = hs._gitleaks(GITLEAKS, p, set())
        self.assertEqual(estado, "HALLAZGOS")
        self.assertTrue(any(h.regla == "SECRETO_EN_CODIGO" and h.grado == "BLOQUEA" and h.archivo == "config/credenciales.ini" for h in hall))
        clave = "AKIA" + "FALSOEJEMPLO" + "2345"
        self.assertTrue(all(clave not in h.mensaje for h in hall))
        r = oq.revisar(c, externas=True, escribir_informe=False)
        self.assertEqual(r.codigo(), 1)
        self.assertEqual(dict(r.herramientas)["gitleaks"], "HALLAZGOS")

    def test_proyecto_limpio_ok(self):
        estado, hall = hs._gitleaks(GITLEAKS, comun.Proyecto(self.tmp / "go_limpio"), set())
        self.assertEqual((estado, hall), ("OK", []))


class TestKit(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        import kit_proyecto
        cls.kit = kit_proyecto

    def test_kit_genera_y_no_sobrescribe(self):
        lab = self.tmp / "lab" / "demo"
        out = self.tmp / "kit_salida"
        rc = self.kit.main([str(self.tmp / "node_malo"), "--nombre", "demo", "--lab", str(lab), "--salida", str(out)])
        self.assertEqual(rc, 0)
        for rel in ("KIT_demo.md", ".revisor_excepciones.plantilla", "semgrep_proyecto.yml"):
            self.assertTrue((out / rel).is_file(), rel)
        for rel in ("docker-compose.yml", "LEEME.md", "ALCANCE.md", ".gitignore"):
            self.assertTrue((lab / rel).is_file(), rel)
        compose = (lab / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("internal: true", compose)
        self.assertIn(":ro", compose)
        self.assertIn("node", compose)
        self.assertNotIn("0.0.0.0", compose)
        kit_md = (out / "KIT_demo.md").read_text(encoding="utf-8")
        self.assertIn("node", kit_md)
        self.assertIn("gitleaks", kit_md)
        (lab / "LEEME.md").write_text("MIO", encoding="utf-8")
        rc = self.kit.main([str(self.tmp / "node_malo"), "--nombre", "demo", "--lab", str(lab), "--salida", str(out)])
        self.assertNotEqual(rc, 0)
        self.assertEqual((lab / "LEEME.md").read_text(encoding="utf-8"), "MIO")
        rc = self.kit.main([str(self.tmp / "node_malo"), "--nombre", "demo", "--lab", str(lab), "--salida", str(out), "--forzar"])
        self.assertEqual(rc, 0)
        self.assertNotEqual((lab / "LEEME.md").read_text(encoding="utf-8"), "MIO")

    def test_movil_incluye_mobsf_en_loopback(self):
        lab = self.tmp / "lab" / "movil"
        self.kit.main([str(self.tmp / "android_malo"), "--nombre", "movil", "--lab", str(lab), "--salida", str(self.tmp / "kit2")])
        compose = (lab / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("mobsf", compose)
        self.assertIn("127.0.0.1:", compose)
        self.assertIn("movil", compose)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    unittest.main(verbosity=1)
