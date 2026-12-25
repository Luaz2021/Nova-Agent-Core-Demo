"""El cotejo de 'Nova, reparate': vuelve a lo oficial, guarda lo del usuario y lo dice."""
import shutil
import sys
import unittest

from comun import REPO, Caso, copia_de_trabajo, generar


class Reparar(Caso):
    def test_cotejo(self):
        repo = self.tmp / "repo"
        repo.mkdir()
        copia_de_trabajo(repo, entera=False)
        generar(repo, "99.0")
        self.correr(sys.executable, repo / "scripts/actualizar_nova.py", "--instalar", repo)

        def cotejo(codigo: int = 0) -> str:
            return self.correr(sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import nova_reparar as r; "
                               "sys.exit(0 if r.paso_cotejo() else 1)", self.gemini / "antigravity/scripts", repo=repo, codigo=codigo)

        (self.gemini / "nova_core/nova_hook.py").unlink()  # se ha perdido un archivo
        self.poner("antigravity/scripts/nova_bot.py", "# mio\n")
        salida = cotejo()
        self.assertIn("1 archivos retocados por ti", salida)
        self.assertEqual((self.gemini / "nova_core/nova_hook.py").read_bytes(), (REPO / "nova_core/nova_hook.py").read_bytes())
        copias = list((self.gemini / "antigravity/backups").rglob("tus_cambios/antigravity/scripts/nova_bot.py"))
        self.assertEqual([c.read_text(encoding="utf-8") for c in copias], ["# mio\n"])
        shutil.rmtree(self.gemini / "nova_core/redaccion")
        (repo / "nova_core/redaccion/base.py").unlink()  # GitHub no lo sirve: tiene que decir el motivo
        self.assertIn("no se pudieron traer", cotejo(codigo=1))


if __name__ == "__main__":
    unittest.main()
