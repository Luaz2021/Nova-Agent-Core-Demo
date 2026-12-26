"""El salto de verdad: una Nova 3.4.4 puesta con SU actualizador, que se actualiza con SU actualizador a esta version."""
import json
import shutil
import subprocess
import sys
import tarfile
import unittest

from comun import ACT, PESADAS, REPO, Caso, copia_de_trabajo, generar, git

TAG = "v3.4.4"
hay_tag = subprocess.run(["git", "-C", str(REPO), "rev-parse", "-q", "--verify", f"refs/tags/{TAG}"],
                         capture_output=True).returncode == 0


@unittest.skipUnless(hay_tag, f"falta la etiqueta {TAG} (git fetch --tags)")
class Desde344(Caso):
    """Una sola prueba mueve la Nova entera (1.300 archivos); las demas, sin las carpetas pesadas, con el mismo codigo."""

    def setUp(self):
        super().setUp()
        self.viejo, self.nuevo = self.tmp / "v344", self.tmp / "nueva"
        self.viejo.mkdir()
        self.nuevo.mkdir()
        tar = self.tmp / "v.tar"
        git(REPO, "archive", "-o", str(tar), TAG, *([] if "entera" in self.id() else [f":(exclude){p}" for p in PESADAS]))
        with tarfile.open(tar) as t:
            t.extractall(self.viejo, filter="data")
        tar.unlink()
        entera = "entera" in self.id()
        if not entera:
            f = self.viejo / "manifest_master.json"
            m = json.loads(f.read_text(encoding="utf-8"))
            m["Components"] = [c for c in m["Components"] if not c["RelativePath"].startswith(PESADAS)]
            f.write_text(json.dumps(m), encoding="utf-8")
        copia_de_trabajo(self.nuevo, entera)
        # algo que cambia, algo nuevo y algo que desaparece, traiga lo que traiga la rama
        with open(self.nuevo / "scripts/nova_bot.py", "a", encoding="utf-8", newline="\n") as f:
            f.write("\n# cambio de prueba\n")
        (self.nuevo / "scripts/nova_novedad.py").write_text("x = 1\n", encoding="utf-8", newline="\n")
        (self.nuevo / "scripts/humanize_check.py").unlink(missing_ok=True)
        self.manifiesto = generar(self.nuevo, "99.0")
        # Instalar la 3.4.4 con su propio codigo, sin su Doctor (en macOS/Linux instalaria librerias)
        self.correr(sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import actualizar_nova as a; "
                    "a.doctor = lambda *x: None; sys.argv = ['x']; sys.exit(a.apply_update())", self.viejo / "scripts", repo=self.viejo)

    def usuario(self) -> dict[str, str]:
        suyo = {
            "config/secrets.env": "CLAVE_INVENTADA=\n", "antigravity/memory/tasks.md": "mis tareas\n",
            "antigravity/memory/napkin.md": "mis apuntes\n", "antigravity/memory/perfil_usuario.json": '{"nombre": "José"}',
            "config/skills/mi-skill/SKILL.md": "mi skill\n", "antigravity/scripts/propio.py": "propio = 1\n",
            "antigravity/scripts/nova_secciones.py": "# retocado, y el oficial no cambia\n",
        }
        # el oficial de este no puede haber cambiado, traiga lo que traiga la rama
        shutil.copyfile(self.viejo / "scripts/nova_secciones.py", self.nuevo / "scripts/nova_secciones.py")
        self.manifiesto = generar(self.nuevo, "99.0")
        for rel, texto in suyo.items():
            self.poner(rel, texto)
        self.poner("antigravity/scripts/nova_bot.py", "# retocado, y el oficial cambia\n")
        return suyo

    def comprobar_salto(self, suyo: dict[str, str]) -> None:
        for rel, texto in suyo.items():
            self.assertEqual(self.texto(rel), texto, rel)
        self.assertIn("cambio de prueba", self.texto("antigravity/scripts/nova_bot.py"))
        copias = list((self.gemini / "antigravity/backups").rglob("tus_cambios/antigravity/scripts/nova_bot.py"))
        self.assertEqual({c.read_text(encoding="utf-8") for c in copias}, {"# retocado, y el oficial cambia\n"})
        self.assertTrue((self.gemini / "antigravity/scripts/nova_novedad.py").exists())
        self.assertFalse((self.gemini / "antigravity/scripts/humanize_check.py").exists())
        self.assertTrue((self.gemini / "antigravity/scripts/nova_sync.py").exists())
        self.assertIn("AL_DIA", self.act("--check", repo=self.nuevo))
        instalado = json.loads(self.texto("antigravity/manifest_master.json"))
        self.assertEqual(instalado["Version"], "99.0")
        mapa = json.loads(self.texto("antigravity/mapa_local.json"))  # la 3.4.4 no tenia
        self.assertEqual(mapa["version_nova"], "99.0")
        origen = {a["ruta"]: a["origen"] for a in mapa["archivos"]}
        self.assertEqual((origen["antigravity/scripts/propio.py"], origen["config/skills/mi-skill/"], origen["config/GEMINI.md"]),
                         ("usuario", "usuario", "nova"))
        self.assertFalse((self.gemini / "antigravity/estado/actualizando.json").exists())
        hooks = self.texto("config/hooks.json")
        self.assertIn("nova_hook.py", hooks)

    def test_salto_de_la_nova_entera_y_vuelta(self):
        suyo = self.usuario()
        antes = self.foto()
        self.assertEqual((self.gemini / ACT).read_bytes(), (self.viejo / "scripts/actualizar_nova.py").read_bytes())
        self.assertIn("NOVEDAD", self.act("--check", repo=self.nuevo))  # el viejo se entera de que hay version nueva
        salida = self.act(repo=self.nuevo)
        self.assertIn("nova_bot.py", salida)
        self.comprobar_salto(suyo)
        # y se puede volver a la 3.4.4 entera (menos el actualizador, que se queda el nuevo)
        self.act("--volver", repo=self.nuevo)
        despues = self.foto()
        distintos = {k for k in {*antes, *despues} if antes.get(k) != despues.get(k)}
        telemetria = "antigravity/memory/registros/telemetria_hooks.jsonl"  # el hook apunta ahi la prueba que se le hace
        estado = "nova_core/.nova_hooks_estado.json"  # y el hook nuevo, la escritura que le deniega en esa misma prueba
        self.assertLessEqual(distintos, {ACT, "antigravity/manifest_master.json", telemetria, estado})
        e0, e1 = (json.loads(x.get(estado, b"{}")) for x in (antes, despues))
        self.assertLessEqual({k for k in {*e0, *e1} if e0.get(k) != e1.get(k)}, {"denegadas:actualizador-prueba"})
        viejas, ahora = antes.get(telemetria, b""), despues.get(telemetria, b"")
        self.assertTrue(ahora.startswith(viejas))
        self.assertEqual({json.loads(x)["conv"] for x in ahora[len(viejas):].splitlines()} - {"actualiz"}, set())
        self.assertEqual(json.loads(self.texto("antigravity/manifest_master.json"))["Version"], "3.4.4")

    def test_salto_cortado_en_el_primer_paso(self):
        """Al viejo se le corta la red justo tras renovarse: el siguiente intento (o el hook) lo termina bien."""
        suyo = self.usuario()
        puente = self.nuevo / "adapters/puente/manifiesto_puente.json"
        guardado = puente.read_bytes()
        puente.unlink()
        self.act(repo=self.nuevo, codigo=None)
        puente.write_bytes(guardado)
        self.act(repo=self.nuevo)
        self.comprobar_salto(suyo)

    def test_salto_cortado_a_medias(self):
        suyo = self.usuario()
        self.act(repo=self.nuevo, codigo=9, NOVA_PRUEBAS_CORTE="1")
        self.act(repo=self.nuevo)
        self.comprobar_salto(suyo)

    def test_reparar_viejo_da_el_salto(self):
        """La 3.4.4 tambien llega con 'Nova, reparate', que llama al actualizador con --force."""
        suyo = self.usuario()
        self.act("--force", repo=self.nuevo)
        suyo.pop("antigravity/scripts/nova_secciones.py")  # --force devuelve lo oficial... con copia
        self.comprobar_salto(suyo)
        self.assertEqual(len(list((self.gemini / "antigravity/backups").rglob("tus_cambios/antigravity/scripts/nova_secciones.py"))), 1)

    def test_salto_con_el_instalador(self):
        suyo = self.usuario()
        self.correr(sys.executable, self.nuevo / "scripts/actualizar_nova.py", "--instalar", self.nuevo)
        self.poner("config/hooks.json", "nova_hook.py")  # los hooks los registra luego el instalador
        self.comprobar_salto(suyo)


if __name__ == "__main__":
    unittest.main()
