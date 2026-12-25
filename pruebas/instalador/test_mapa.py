"""El mapa local de cada Nova y el modo actualizacion (la marca que hace que los hooks dejen paso)."""
import json
import subprocess
import sys
import unittest

import test_actualizador as base
from comun import entorno

HOOK_BUENO = """import json, sys
d = json.load(sys.stdin)
print(json.dumps({"decision": "deny" if d["toolCall"]["name"] == "write_to_file" else "allow"}))
"""
MAPA, MARCA = "antigravity/mapa_local.json", "antigravity/estado/actualizando.json"


class Mapa(base.Mini):
    def mapa(self) -> dict:
        return json.loads(self.texto(MAPA))

    def archivos(self) -> dict[str, tuple[str, str]]:
        return {a["ruta"]: (a["origen"], a["estado"]) for a in self.mapa()["archivos"]}

    def test_formato(self):
        self.usuario()
        self.publicar(base.CAMBIOS_V2, "2.0")
        self.act(repo=self.repo)
        m, a = self.mapa(), self.archivos()
        self.assertEqual(set(m), {"esquema", "version_nova", "sistema", "actualizado", "piezas", "archivos", "historial"})
        self.assertEqual({k for x in m["archivos"] for k in x}, {"ruta", "huella", "origen", "estado"})
        self.assertEqual({k for x in m["piezas"] for k in x}, {"nombre", "version", "activa"})
        self.assertEqual((m["esquema"], m["version_nova"]), (1, "2.0"))
        self.assertEqual(m["sistema"], {"win32": "Windows", "darwin": "macOS"}.get(sys.platform, "Linux"))
        self.assertEqual(a["config/GEMINI.md"], ("nova", "intacto"))
        self.assertEqual(a["antigravity/scripts/igual.py"], ("nova", "retocado"))
        self.assertEqual(a["antigravity/scripts/viejo.py"], ("nova", "retirado"))
        self.assertEqual(a["antigravity/scripts/propio.py"], ("usuario", "intacto"))
        self.assertEqual(a["antigravity/almacen/skills/mia/SKILL.md"][0], "usuario")
        self.assertEqual([h["version"] for h in m["historial"]], ["1.0", "2.0"])
        self.assertTrue((self.gemini / m["historial"][-1]["copia"]).is_dir())
        texto = self.texto(MAPA)
        for privado in ("José", str(self.casa), "mis tareas", "CLAVE_INVENTADA", "memory/tasks.md", "secrets"):
            self.assertNotIn(privado, texto)

    def test_mapa_que_falta_o_esta_roto(self):
        """Se rehace, y la actualizacion hace exactamente lo mismo que con el mapa bueno."""
        self.usuario()
        self.act("--mapa", repo=self.repo)
        bueno = self.mapa()
        sin_huella = {**bueno, "archivos": [{**x, "huella": "?"} for x in bueno["archivos"]]}
        for roto in (None, "", "{a medias", "[]", "{}", json.dumps({**bueno, "esquema": 99}), json.dumps(sin_huella),
                     json.dumps({**bueno, "version_nova": "0.1"}), json.dumps({**bueno, "archivos": ["x"]})):
            with self.subTest(roto=str(roto)[:30]):
                if roto is None:
                    (self.gemini / MAPA).unlink()
                else:
                    self.poner(MAPA, roto)
                self.act("--check", repo=self.repo)
                self.assertEqual(self.mapa()["archivos"], bueno["archivos"])
        self.poner(MAPA, "{a medias")
        self.publicar(base.CAMBIOS_V2, "2.0")
        self.assertIn("[MAPA]", self.act(repo=self.repo))
        self.assertEqual(self.texto("antigravity/scripts/igual.py"), "igual = 'mio'\n")
        self.assertEqual((self.copia() / "tus_cambios/antigravity/scripts/util.py").read_text(encoding="utf-8"), "u = 'mio'\n")
        self.assertEqual(self.mapa()["version_nova"], "2.0")

    def test_el_ensayo_no_escribe_el_mapa(self):
        (self.gemini / MAPA).unlink()
        self.act("--ensayo", repo=self.repo)
        self.assertFalse((self.gemini / MAPA).exists())

    def test_volver_pone_el_mapa_de_antes(self):
        self.act("--mapa", repo=self.repo)
        antes = self.mapa()["archivos"]
        self.publicar(base.CAMBIOS_V2, "2.0")
        self.act(repo=self.repo)
        self.act("--volver", repo=self.repo)
        self.assertEqual(self.mapa()["archivos"], antes)
        self.assertEqual((self.mapa()["version_nova"], self.mapa()["historial"][-1]["estado"]), ("1.0", "revertida"))

    # ---------------------------------------------------------------- modo actualizacion
    def test_la_marca_se_cierra_sola(self):
        self.publicar({**base.CAMBIOS_V2, "nova_core/nova_hook.py": HOOK_BUENO}, "2.0")
        self.act(repo=self.repo)
        self.assertFalse((self.gemini / MARCA).exists())

    def test_corte_a_medias_los_frenos_vuelven(self):
        self.publicar(base.CAMBIOS_V2, "2.0")
        self.act(repo=self.repo, codigo=9, NOVA_PRUEBAS_CORTE="2")
        m = json.loads(self.texto(MARCA))  # se quedo abierta: no la da por buena nadie, porque...
        self.assertEqual(set(m), {"esquema", "proceso", "programa", "version", "abierta", "caduca"})
        self.assertEqual((m["version"], m["caduca"] - m["abierta"]), ("2.0", 900))
        # ...el candado lo suelta el sistema al morir el proceso
        codigo = "import runpy, sys\nm = runpy.run_path(sys.argv[1])\nwith m['candado'](): print('libre')"
        r = subprocess.run([sys.executable, "-c", codigo, str(self.gemini / base.ACT)], capture_output=True, text=True,
                           env=entorno(self.casa, self.repo))
        self.assertIn("libre", r.stdout)
        self.act(repo=self.repo)  # y la siguiente ejecucion la quita
        self.assertFalse((self.gemini / MARCA).exists())
        self.assertEqual(self.mapa()["version_nova"], "2.0")

    def test_hook_nuevo_que_falla_vuelve_el_anterior(self):
        self.publicar({"nova_core/nova_hook.py": HOOK_BUENO}, "1.5")
        self.act(repo=self.repo)
        self.assertEqual(self.texto("nova_core/nova_hook.py"), HOOK_BUENO)
        antes = self.foto()
        malos = {"no arranca": "esto no es python (\n", "no frena": HOOK_BUENO.replace("deny", "allow"),
                 "lo frena todo": 'print(\'{"decision": "deny"}\')\n', "solo frena con la marca puesta": HOOK_BUENO.replace(
                     "d = json", "import pathlib\nif not (pathlib.Path(__file__).parents[1] / '" + MARCA + "').exists(): "
                     "print('{\"decision\": \"allow\"}'); sys.exit()\nd = json")}
        for i, (nombre, codigo) in enumerate(malos.items()):
            with self.subTest(nombre):
                self.publicar({**(base.CAMBIOS_V2 if i == 0 else {}), "nova_core/nova_hook.py": codigo}, f"2.{i}")
                self.assertIn("sigue como estaba", self.act(repo=self.repo, codigo=2))
                self.igual(antes)
                self.assertFalse((self.gemini / MARCA).exists())
                self.assertFalse((self.gemini / "antigravity/memory/actualizacion_a_medias.json").exists())
        self.publicar({"nova_core/nova_hook.py": HOOK_BUENO + "# 3\n"}, "3.0")  # el arreglo si entra
        self.act(repo=self.repo)
        self.assertEqual(self.texto("nova_core/nova_hook.py"), HOOK_BUENO + "# 3\n")

    def test_los_hooks_van_los_ultimos(self):
        self.publicar({**base.CAMBIOS_V2, "nova_core/nova_hook.py": HOOK_BUENO}, "2.0")
        self.act(repo=self.repo, codigo=9, NOVA_PRUEBAS_CORTE="8")
        self.assertEqual(self.texto("nova_core/a.py"), "a = 1\n")  # ni uno de los hooks...
        for rel, texto in base.CAMBIOS_V2.items():  # ...y todo lo demas, ya puesto
            if rel.startswith("scripts/") and texto:
                self.assertEqual(self.texto("antigravity/" + rel), texto)


if __name__ == "__main__":
    unittest.main()
