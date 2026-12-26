"""El generador del manifiesto: mismo resultado en todos los sistemas y nada sin clasificar."""
import json
import subprocess
import sys
import unittest

from comun import Caso, copia_de_trabajo, generar, git


class Manifiesto(Caso):
    def setUp(self):
        super().setUp()
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        copia_de_trabajo(self.repo, entera=False)
        self.m = generar(self.repo, "99.0")

    def generador(self, *args: str) -> tuple[int, str]:
        r = subprocess.run([sys.executable, str(self.repo / "herramientas_autor/generar_manifest.py"), *args],
                           capture_output=True, text=True, encoding="utf-8")
        return r.returncode, r.stdout + r.stderr

    def test_puente_para_el_actualizador_viejo(self):
        self.assertEqual([c["RelativePath"] for c in self.m["Components"]],
                         ["scripts/actualizar_nova.py", "adapters/puente/manifiesto_puente.json"])

    def test_mismo_resultado_con_crlf_y_sin_permisos(self):
        antes = (self.repo / "manifest_master.json").read_bytes()
        for rel in ("GEMINI.md", "scripts/nova_bot.py", "scripts/nova_buffer_guardian.sh"):
            p = self.repo / rel
            p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        self.assertEqual(self.generador("--comprobar")[0], 0)
        m = self.repo / "manifest_master.json"
        m.write_text(json.dumps(self.m, indent=2), encoding="utf-8")  # otro formato, mismo contenido
        self.assertEqual(self.generador("--comprobar")[0], 0)
        self.assertEqual(self.generador("--version", "99.0")[0], 0)
        self.assertEqual((self.repo / "manifest_master.json").read_bytes(), antes)
        self.assertNotIn(b"\r", antes)
        origenes = [a["Origen"] for a in self.m["Archivos"]]
        self.assertEqual(origenes, sorted(origenes))

    def test_permiso_de_ejecucion_sale_de_git(self):
        (self.repo / "scripts/lanzar").write_text("#!/bin/sh\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "update-index", "--chmod=+x", "scripts/lanzar")
        self.assertEqual(self.generador("--version", "99.1")[0], 0)
        m = json.loads((self.repo / "manifest_master.json").read_text(encoding="utf-8"))
        ejecutables = {a["Origen"] for a in m["Archivos"] if a.get("Ejecutable")}
        self.assertIn("scripts/lanzar", ejecutables)
        self.assertIn("scripts/nova_buffer_guardian.sh", ejecutables)
        self.assertNotIn("scripts/nova_bot.py", ejecutables)

    def test_comprobar_avisa_si_esta_viejo(self):
        (self.repo / "GEMINI.md").write_text("otra cosa\n", encoding="utf-8")
        codigo, salida = self.generador("--comprobar")
        self.assertEqual(codigo, 1)
        self.assertIn("config/GEMINI.md", salida)

    def test_frena_lo_que_no_debe_publicarse(self):
        casos = {"carpeta_nueva/a.py": "no se sabe donde",
                 "nova_core/secrets_mios.json": "claves", "scripts/aux.py": "tres sistemas"}
        for rel, motivo in casos.items():
            with self.subTest(rel):
                # a traves del indice: en Windows algunos de estos nombres no se pueden ni crear
                h = subprocess.run(["git", "-C", str(self.repo), "hash-object", "-w", "--stdin"], input=b"x",
                                   capture_output=True, check=True).stdout.decode().strip()
                git(self.repo, "update-index", "--add", "--cacheinfo", f"100644,{h},{rel}")
                codigo, salida = self.generador("--version", "99.2")
                self.assertNotEqual(codigo, 0)
                self.assertIn(motivo, salida)
                git(self.repo, "rm", "-q", "--cached", rel)

    def test_choque_de_mayusculas(self):
        h = git(self.repo, "rev-parse", ":GEMINI.md").strip()
        git(self.repo, "update-index", "--add", "--cacheinfo", f"100644,{h},scripts/NOVA_BOT.py")
        self.assertIn("mismo archivo", self.generador("--version", "99.2")[1])

    def test_el_historial_crece_con_lo_publicado(self):
        viejo = next(a for a in self.m["Archivos"] if a["Origen"] == "GEMINI.md")["SHA256"][:16]
        (self.repo / "GEMINI.md").write_text("reglas nuevas\n", encoding="utf-8")
        m = generar(self.repo, "99.1")
        self.assertIn(viejo, next(a for a in m["Archivos"] if a["Origen"] == "GEMINI.md")["Previas"])


if __name__ == "__main__":
    unittest.main()
