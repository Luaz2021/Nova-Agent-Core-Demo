"""Tests de las herramientas de nube SIN red ni claves reales (valores inventados, carpeta temporal)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(AQUI.parent / "trello"), str(AQUI.parents[1] / "scripts")]

import nova_external_shield as escudo  # noqa: E402

try:
    import nova_claves

    CON_COFRE = hasattr(nova_claves, "clave")
except ImportError:
    CON_COFRE = False


class Escudo(unittest.TestCase):
    def test_archivos_que_no_salen(self):
        for n in (".env", ".env.local", "id_rsa", "cert.pem", "datos.sqlite", r"C:\x\secrets.json", "copia.dump"):
            self.assertTrue(escudo.archivo_vetado(n), n)
        for n in (".env.example", "app.py", "README.md", "keyboard.js"):
            self.assertFalse(escudo.archivo_vetado(n), n)

    def test_secreto_real_mira_el_valor_no_la_palabra(self):
        for t in ('password = "' + "Zx9" * 5 + '"', "sk-" + "or-v1-" + "a1b2" * 8, "postgres://ana:" + "q8w7e6r5" + "@bd/x",
                  "persona@" + "correo.es", "12345678" + "Z"):
            self.assertTrue(escudo.secreto_real(t)[0], t)
        for t in ('password = "changeme"', "campo password obligatorio", "git push a github", "hola@example.com"):
            self.assertFalse(escudo.secreto_real(t)[0], t)

    def test_el_motivo_no_ensena_el_valor(self):
        valor = "Zx9" * 5
        self.assertNotIn(valor, escudo.secreto_real(f'password = "{valor}"')[1])

    def test_anonimizar_en_los_tres_sistemas(self):
        with mock.patch.object(escudo, "_palabras_privadas", return_value=[r"\bAcme\b"]), \
                mock.patch.object(escudo.os.path, "expanduser", return_value="/home/pepita"):
            for ruta in (r"C:\Users\pepita\app\a.py", "/home/pepita/app/a.py", "/Users/pepita/app/a.py"):
                r = escudo.anonimizar(f"{ruta} de Pepita para acme")
                self.assertNotIn("pepita", r.lower())
                self.assertNotIn("acme", r.lower())
                self.assertIn("a.py", r)


@unittest.skipUnless(CON_COFRE, "necesita scripts/nova_claves.py con clave() (Nova v4)")
class Claves(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.casa = Path(tmp.name)
        self.cofre = self.casa / "secrets.env"
        limpio = {k: v for k, v in os.environ.items() if not k.startswith(("TRELLO_", "GMAIL_", "GROQ_", "YOUTUBE_"))}
        for p in (mock.patch.dict(os.environ, limpio, clear=True), mock.patch.object(nova_claves, "SECRETS", self.cofre),
                  mock.patch.object(Path, "home", return_value=self.casa)):
            p.start()
            self.addCleanup(p.stop)

    def test_leen_del_cofre_local(self):
        import gmail_api_client
        import groq_zero_token_client
        import trello
        import youtube_api_client

        self.cofre.write_text("TRELLO_API_KEY=k1\nTRELLO_TOKEN=t1\nGMAIL_USER=a\nGMAIL_APP_PASSWORD=b c d\n"
                              "GROQ_API_KEY=g1\nYOUTUBE_API_KEY=y1\n", encoding="utf-8")
        self.assertEqual(trello.credenciales(), ("k1", "t1"))
        self.assertEqual(gmail_api_client.load_vault_credentials(), ("a", "bcd"))
        self.assertEqual(groq_zero_token_client.get_groq_key(), "g1")
        self.assertEqual(youtube_api_client.get_api_key(), "y1")

    def test_trello_conserva_el_cofre_antiguo(self):
        import trello

        viejo = self.casa / ".gemini" / "antigravity" / "vault"
        viejo.mkdir(parents=True)
        (viejo / "secrets.json").write_text(json.dumps({"trello_api_key": "v1", "trello_token": "v2"}), encoding="utf-8")
        self.assertEqual(trello.credenciales(), ("v1", "v2"))

    def test_sin_clave_dice_cual_falta(self):
        import trello

        with self.assertRaises(SystemExit) as e:
            trello.credenciales()
        self.assertIn("TRELLO_TOKEN", str(e.exception))


if __name__ == "__main__":
    unittest.main()
