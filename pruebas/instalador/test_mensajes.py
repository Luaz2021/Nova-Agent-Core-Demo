"""/creador, /reportar-fallo y /enviar-informe: solo dicen [ENVIADO] si GitHub lo confirma, y nada privado sale del equipo."""
import json
import re
import sys
import unittest

from comun import WIN, Caso, copia_de_trabajo, generar

S = "antigravity/scripts/enviar_feedback.py"
DEL_CREADOR = "antigravity/memory/para_el_creador"


class Mensajes(Caso):
    def setUp(self):
        super().setUp()
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        copia_de_trabajo(self.repo, entera=False)
        generar(self.repo, "99.0")
        self.correr(sys.executable, self.repo / "scripts/actualizar_nova.py", "--instalar", self.repo)
        self.recibido = self.tmp / "recibido.json"

    def gh(self, sesion: bool = True, acepta: bool = True) -> str:
        """Un gh de mentira: apunta lo que recibiria GitHub."""
        codigo = self.tmp / "gh_falso.py"
        codigo.write_text(f"""import pathlib, sys
a = sys.argv[1:]
if a[:2] == ['api', 'user']: sys.exit(0 if {sesion} else 1)
assert a[1] == 'repos/Luaz2021/Nova-Agent-Core-Demo/issues', a
pathlib.Path(r'{self.recibido}').write_bytes(sys.stdin.buffer.read())
if not {acepta}: sys.exit(1)
print('{{"number": 77, "html_url": "https://github.com/Luaz2021/Nova-Agent-Core-Demo/issues/77"}}')
""", encoding="utf-8")
        lanza = self.tmp / ("gh.cmd" if WIN else "gh")
        lanza.write_text(f'@"{sys.executable}" "{codigo}" %*\n' if WIN else f'#!/bin/sh\nexec "{sys.executable}" "{codigo}" "$@"\n')
        lanza.chmod(0o755)
        return str(lanza)

    def msg(self, *args: str, codigo: int = 0, **extra: str) -> str:
        return self.correr(sys.executable, self.gemini / S, *args, repo=self.repo, codigo=codigo, **extra)

    def test_envio(self):
        privado = f"hola ñ, mira {self.casa}/Desktop/x.py de ana@example.com en 192.168.1.20 con token=abcdef123456"
        # Sin gh, sin sesion o si GitHub lo rechaza: NO esta enviado, lo dice y deja el archivo
        for extra in ({}, {"NOVA_PRUEBAS_GH": self.gh(sesion=False)}, {"NOVA_PRUEBAS_GH": self.gh(acepta=False)}):
            salida = self.msg("mensaje", privado, codigo=3, **extra)
            self.assertIn("[NO ENVIADO]", salida)
            self.assertNotIn("[ENVIADO]", salida)
            self.assertNotIn("[OK]", salida)
        self.assertTrue(list((self.gemini / DEL_CREADOR).glob("*_mensaje.md")))
        salida = self.msg("mensaje", privado, NOVA_PRUEBAS_GH=self.gh())
        self.assertIn("[ENVIADO] Aviso n. 77: https://github.com/", salida)
        d = json.loads(self.recibido.read_text(encoding="utf-8"))
        self.assertEqual(d["labels"], ["buzon-creador"])
        self.assertIn("hola ñ", d["body"])
        for secreto in ("José", "Pérez", "ana@", "192.168", "abcdef123456"):
            self.assertNotIn(secreto, d["title"] + d["body"])
        self.msg(codigo=2)
        self.msg("mensaje", codigo=2)

    def test_fallo_con_cambios(self):
        util = "antigravity/scripts/nova_bot.py"
        self.poner(util, self.texto(util) + "ARREGLO = 'para mac'\n")
        self.poner("antigravity/scripts/mio.py", "contenido_mio = 1\n")
        self.poner("config/GEMINI.md", self.texto("config/GEMINI.md") + "regla personal\n")
        self.msg("fix", "--enviar", codigo=2, NOVA_PRUEBAS_GH=self.gh())  # no hay nada preparado
        salida = self.msg("fix", "el bot no arranca", "faltaba algo", "lo puse", NOVA_PRUEBAS_GH=self.gh())
        self.assertIn("AUN NO ENVIADO", salida)
        self.assertFalse(self.recibido.exists(), "sin --enviar no sale nada")
        vista = self.gemini / DEL_CREADOR / "fallo.md"
        texto = vista.read_text(encoding="utf-8")
        for t in ("el bot no arranca", "faltaba algo", "lo puse", "+ARREGLO = 'para mac'", "- antigravity/scripts/mio.py", "Nova v99.0"):
            self.assertIn(t, texto)
        for t in ("contenido_mio", "regla personal"):  # lo del usuario no se publica
            self.assertNotIn(t, texto)
        self.assertEqual(len(re.findall(r"^\+[^+]", texto, re.M)), 1, "solo sale la linea cambiada")
        vista.write_text(texto + "nota revisada\n", encoding="utf-8")
        self.msg("fix", "--enviar", codigo=3)
        self.assertTrue(vista.exists(), "si no sale, sigue preparado")
        self.assertIn("[ENVIADO]", self.msg("fix", "--enviar", NOVA_PRUEBAS_GH=self.gh()))
        d = json.loads(self.recibido.read_text(encoding="utf-8"))
        self.assertEqual((d["title"], d["labels"]), ("[Fallo]: el bot no arranca", ["napkin-crowd"]))
        self.assertIn("nota revisada", d["body"])
        self.msg("fix", "--enviar", codigo=2, NOVA_PRUEBAS_GH=self.gh())  # no se manda dos veces
        largo = self.tmp / "informe largo.md"
        largo.write_text("detalle ñ\n" * 9000, encoding="utf-8")
        self.msg("fix", "--archivo", str(largo))
        self.assertIn("No cabe entero", self.msg("fix", "--enviar", codigo=3))
        self.msg("fix", "--enviar", NOVA_PRUEBAS_GH=self.gh())
        self.assertLess(len(json.loads(self.recibido.read_text(encoding="utf-8"))["body"]), 65_536)
        self.msg("fix", "--archivo", "no_existe.md", codigo=2)

    def test_informe(self):
        self.msg("informe", "--enviar", codigo=2, NOVA_PRUEBAS_GH=self.gh())
        self.poner("antigravity/memory/inbox_lecciones.md", "- leccion una\n")
        self.msg("informe", NOVA_PRUEBAS_GH=self.gh())
        self.assertFalse(self.recibido.exists())
        self.msg("informe", "--enviar", codigo=3)
        self.assertFalse((self.gemini / "antigravity/memory/informe_ultimo_envio.txt").exists())
        self.assertIn("[ENVIADO]", self.msg("informe", "--enviar", NOVA_PRUEBAS_GH=self.gh()))
        self.assertIn("leccion una", json.loads(self.recibido.read_text(encoding="utf-8"))["body"])


if __name__ == "__main__":
    unittest.main()
