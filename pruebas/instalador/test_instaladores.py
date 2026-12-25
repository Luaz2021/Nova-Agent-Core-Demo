"""Los instaladores de verdad (install.ps1, install.sh y los lanzadores), con un HOME temporal."""
import json
import re
import shutil
import subprocess
import sys
import unittest

from comun import REPO, WIN, Caso, copia_de_trabajo, entorno, generar

PS = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]


class Instaladores(Caso):
    def setUp(self):
        super().setUp()
        self.repo = self.tmp / "desc arga"
        self.repo.mkdir()
        copia_de_trabajo(self.repo, entera=False)
        generar(self.repo, "99.0")

    def instalar(self, codigo: int = 0, **extra) -> str:
        orden = [*PS, self.repo / "adapters/windows/install.ps1"] if WIN else ["sh", self.repo / "adapters/linux/install.sh"]
        return self.correr(*orden, codigo=codigo, **{"NOVA_NOMBRE": "Iñaki O'Neil", **extra})

    def lanzador(self, **extra) -> str:
        orden = ["cmd.exe", "/c", self.repo / "instalar_nova.bat"] if WIN else ["sh", self.repo / "instalar_nova.sh"]
        return self.correr(*orden, entrada="\n\n", **{"NOVA_ANTIGRAVITY_OK": "1", "NOVA_NOMBRE": "Ana", **extra})

    def perfil(self) -> dict:
        return json.loads(self.texto("antigravity/memory/perfil_usuario.json"))

    def test_la_casa_falsa_se_respeta(self):
        """Lo primero: si esto falla, las demas estarian tocando la casa de verdad."""
        r = subprocess.run([sys.executable, "-c", "from pathlib import Path; print(Path.home())"], env=entorno(self.casa),
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.stdout.strip(), str(self.casa))
        ps1 = (REPO / "adapters/windows/install.ps1").read_text(encoding="utf-8")
        codigo = "\n".join(l for l in ps1.splitlines() if not l.lstrip().startswith("#"))
        self.assertNotRegex(codigo, r"\$HOME\b|\$\{HOME\}|~[\\/]")

    def test_limpia_y_reinstalar_sin_perder_nada(self):
        self.instalar()
        self.assertEqual(self.perfil()["nombre"], "Iñaki O'Neil")
        self.assertFalse(self.perfil()["telemetry_opt_in"])
        self.assertTrue(self.perfil()["hardware"]["ram_gb"] > 0)
        self.assertIn("nova_hook.py", self.texto("config/hooks.json"))
        for rel in ("config/GEMINI.md", "antigravity/memory/tasks.md", "antigravity/scripts/nova_claves.py"):
            self.assertTrue((self.gemini / rel).is_file(), rel)
        piezas = {p["nombre"]: p["activa"] for p in json.loads(self.texto("antigravity/mapa_local.json"))["piezas"]}
        self.assertTrue(piezas["hooks"] and piezas["nucleo"])
        fuera = {p.name for p in self.casa.iterdir()} - {".gemini", "AppData"}
        self.assertEqual(fuera, set())
        self.assertFalse(list(self.casa.rglob("Nova_SessionGuard.vbs")))
        self.assertFalse((self.casa / "AppData/Local/Python").exists(), "se ha instalado un Python por su cuenta")

        # el usuario usa Nova un tiempo y vuelve a pasar el instalador
        self.poner("antigravity/memory/perfil_usuario.json", json.dumps(
            {"nombre": "Iñaki", "profesion": "panadero", "telemetry_opt_in": True, "extras_ofrecidos": True, "mio": 1}))
        self.poner("antigravity/memory/tasks.md", "mis tareas\n")
        self.poner("config/secrets.env", "CLAVE_INVENTADA=\n")
        self.poner("config/hooks.json", json.dumps({"mi-hook": {"enabled": True}}))
        self.assertIn("Hola de nuevo, Iñaki", self.instalar(NOVA_NOMBRE="Otro"))
        p = self.perfil()
        self.assertEqual((p["nombre"], p["profesion"], p["telemetry_opt_in"], p["extras_ofrecidos"], p["mio"]),
                         ("Iñaki", "panadero", True, True, 1))
        self.assertEqual(self.texto("antigravity/memory/tasks.md"), "mis tareas\n")
        self.assertEqual(self.texto("config/secrets.env"), "CLAVE_INVENTADA=\n")
        hooks = json.loads(self.texto("config/hooks.json"))
        self.assertIn("mi-hook", hooks)
        self.assertGreater(len(hooks), 1)

    def test_lanzador(self):
        self.lanzador()
        self.assertEqual(self.perfil()["nombre"], "Ana")

    def test_perfil_ilegible_se_guarda(self):
        self.poner("antigravity/memory/perfil_usuario.json", "{roto")
        self.instalar()
        self.assertEqual([p.read_text() for p in (self.gemini / "antigravity/memory").glob("*ilegible*")], ["{roto"])

    def test_descarga_incompleta_no_instala(self):
        (self.repo / "nova_core/nova_hook.py").unlink()
        self.assertIn("no se ha instalado", self.instalar(codigo=1))
        self.assertEqual([p for p in self.gemini.rglob("*") if p.is_file()
                          and ".nova_actualizacion" not in p.parts], [])

    def test_sin_claves(self):
        """Las claves van vacias en los ejemplos y Nova arranca sin ninguna."""
        for rel in (".env.example", "mcp_config.example.json"):
            texto = (REPO / rel).read_text(encoding="utf-8")
            self.assertEqual(re.findall(r"(?m)^[ \t]*[\"']?\w*(?:KEY|TOKEN|SECRET|PASSWORD|USER)[\"']?[ \t]*[=:][ \t]*[\"']?[^\s\"',]+",
                                        texto), [], rel)
        self.assertRegex((REPO / ".env.example").read_text(encoding="utf-8"), r"(?m)^OPENROUTER_API_KEY=\s*$")
        self.instalar()
        self.assertFalse((self.gemini / "config/secrets.env").exists())
        pedido = json.dumps({"toolCall": {"name": "read_file", "args": {"Path": "a.txt"}}, "transcriptPath": "",
                             "conversationId": "prueba", "workspacePaths": []})
        salida = self.correr(sys.executable, self.gemini / "nova_core/nova_hook.py", entrada=pedido)
        self.assertIn("decision", json.loads(salida.strip().splitlines()[-1]))

    @unittest.skipUnless(WIN and shutil.which("bash"), "ensayo del .sh con el bash de Windows")
    def test_sh_con_git_bash(self):
        """No sustituye a probarlo en macOS o Linux: solo comprueba que el script va de principio a fin."""
        self.correr(shutil.which("bash"), (self.repo / "adapters/macos/install.sh").as_posix(), NOVA_NOMBRE="Eva")
        self.assertEqual(self.perfil()["nombre"], "Eva")


if __name__ == "__main__":
    unittest.main()
