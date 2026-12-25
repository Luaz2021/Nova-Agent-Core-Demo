"""El actualizador con una Nova pequena inventada: cada regla por separado, cortes a medias y vuelta atras."""
import json
import os
import shutil
import subprocess
import sys
import unittest

from comun import ACT, REPO, WIN, Caso, entorno, generar, git

V1 = {
    "GEMINI.md": "reglas 1\n", "AYUDA.md": "ayuda 1\n",
    "scripts/util.py": "u = 1\n", "scripts/igual.py": "igual = 1\n", "scripts/viejo.py": "viejo = 1\n",
    "scripts/viejo_retocado.py": "vr = 1\n", "scripts/nova_sync.py": "sync = 1\n", "scripts/arranca.sh": "#!/bin/sh\necho 1\n",
    "nova_core/nova_hooks_config.json": '{"modo": "bloqueo"}\n', "nova_core/a.py": "a = 1\n",
    "memory_templates/tasks.template.md": "tareas 1\n", "memory_templates/napkin.template.md": "servilleta 1\n",
    "memory_templates/protocolo.md": "protocolo 1\n", "skills/index-uno/SKILL.md": "uno 1\n",
    "almacen/skills/oficial/SKILL.md": "oficial 1\n",
}
CAMBIOS_V2 = {
    "GEMINI.md": "reglas 2\n", "scripts/util.py": "u = 2\n", "scripts/viejo.py": None, "scripts/viejo_retocado.py": None,
    "scripts/nova_sync.py": None, "scripts/carpeta nueva/ñu.py": "n = 2\n", "nova_core/a.py": "a = 2\n",
    "nova_core/nova_hooks_config.json": '{"modo": "bloqueo", "nuevo": 1}\n', "memory_templates/protocolo.md": "protocolo 2\n",
    "memory_templates/napkin.template.md": "servilleta 2\n", "almacen/skills/mia/SKILL.md": "la de Nova\n",
    "almacen/skills/mia/extra.md": "extra de Nova\n", "almacen/skills/oficial/SKILL.md": "oficial 2\n",
}


class Actualizador(Caso):
    def setUp(self):
        super().setUp()
        self.repo = self.tmp / "repo"
        for rel in ("herramientas_autor/generar_manifest.py", "scripts/actualizar_nova.py",
                    "adapters/puente/manifiesto_puente.json"):
            (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / rel, self.repo / rel)
        git(self.tmp, "init", "-q", str(self.repo))
        self.publicar(V1, "1.0")
        self.instalar()

    def publicar(self, cambios: dict, version: str) -> dict:
        for rel, texto in cambios.items():
            p = self.repo / rel
            if texto is None:
                p.unlink()
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(texto, encoding="utf-8", newline="\n")
        return generar(self.repo, version)

    def instalar(self, codigo: int = 0, **extra) -> str:
        return self.correr(sys.executable, self.repo / "scripts/actualizar_nova.py", "--instalar", self.repo, codigo=codigo, **extra)

    def usuario(self) -> None:
        """Alguien que usa Nova: retoca cosas, tiene memoria, claves y una skill suya."""
        self.poner("config/secrets.env", "CLAVE_INVENTADA=\n")
        self.poner("config/mcp_config.json", "{}")
        self.poner("antigravity/memory/tasks.md", "mis tareas\n")
        self.poner("antigravity/memory/napkin.md", "mis apuntes\n")
        self.poner("antigravity/memory/perfil_usuario.json", '{"nombre": "José"}')
        self.poner("antigravity/memory/protocolo.md", "mi protocolo\n")
        self.poner("antigravity/almacen/skills/mia/SKILL.md", "la mia\n")
        self.poner("antigravity/scripts/util.py", "u = 'mio'\n")
        self.poner("antigravity/scripts/igual.py", "igual = 'mio'\n")
        self.poner("antigravity/scripts/viejo_retocado.py", "vr = 'mio'\n")
        self.poner("antigravity/scripts/propio.py", "propio = 1\n")
        self.poner("nova_core/nova_hooks_config.json", '{"modo": "registro"}\n')

    def copia(self):
        return sorted((self.gemini / "antigravity/backups").glob("backup_previo_*"))[-1]

    # ---------------------------------------------------------------- instalar
    def test_instalacion_limpia(self):
        self.assertEqual(self.texto("config/GEMINI.md"), "reglas 1\n")
        self.assertEqual(self.texto("antigravity/memory/tasks.md"), "tareas 1\n")
        self.assertEqual(self.texto("antigravity/memory/napkin_oficial.md"), "servilleta 1\n")
        self.assertFalse((self.gemini / "adapters").exists())
        self.assertIn("AL_DIA", self.act("--check", repo=self.repo))
        if not WIN:
            self.assertTrue(os.access(self.gemini / "antigravity/scripts/arranca.sh", os.X_OK))
            self.assertEqual((self.copia().stat().st_mode & 0o777), 0o700)

    def test_reinstalar_no_pierde_nada(self):
        self.usuario()
        antes = self.foto()
        self.instalar()
        self.assertEqual({k: v for k, v in self.foto().items() if k != "antigravity/manifest_master.json"},
                         {k: v for k, v in antes.items() if k != "antigravity/manifest_master.json"})

    # ---------------------------------------------------------------- actualizar
    def test_cada_archivo_segun_quien_lo_toco(self):
        self.usuario()
        self.publicar(CAMBIOS_V2, "2.0")
        antes = self.foto()
        ensayo = self.act("--ensayo", repo=self.repo)
        self.assertIn("antigravity/scripts/util.py", ensayo)
        self.assertEqual(self.foto(), antes, "el ensayo no puede escribir")
        self.assertIn("NOVEDAD", self.act("--check", repo=self.repo))
        salida = self.act(repo=self.repo)

        self.assertEqual(self.texto("config/GEMINI.md"), "reglas 2\n")  # sin tocar -> nueva
        self.assertEqual(self.texto("antigravity/scripts/carpeta nueva/ñu.py"), "n = 2\n")
        self.assertEqual(self.texto("antigravity/scripts/util.py"), "u = 2\n")  # retocada -> nueva, con la suya guardada
        copia = self.copia()
        self.assertEqual((copia / "tus_cambios/antigravity/scripts/util.py").read_text(encoding="utf-8"), "u = 'mio'\n")
        self.assertIn("antigravity/scripts/util.py", salida)
        self.assertIn("antigravity/scripts/util.py", (copia / "INFORME.md").read_text(encoding="utf-8"))
        aviso = json.loads(self.texto("antigravity/memory/actualizacion_resultado.json"))
        self.assertEqual(aviso["retocado"], ["antigravity/scripts/util.py"])
        for rel in ("config/secrets.env", "config/mcp_config.json", "antigravity/memory/tasks.md", "antigravity/memory/napkin.md",
                    "antigravity/memory/perfil_usuario.json", "antigravity/memory/protocolo.md",
                    "antigravity/almacen/skills/mia/SKILL.md", "antigravity/scripts/igual.py", "antigravity/scripts/propio.py",
                    "antigravity/scripts/viejo_retocado.py", "nova_core/nova_hooks_config.json", "antigravity/scripts/nova_sync.py"):
            self.assertEqual((self.gemini / rel).read_bytes(), antes[rel], rel)
        self.assertFalse((self.gemini / "antigravity/almacen/skills/mia/extra.md").exists())
        self.assertFalse((self.gemini / "antigravity/scripts/viejo.py").exists())  # retirado: esta en la copia
        self.assertTrue((copia / "antigravity/scripts/viejo.py").exists())
        self.assertEqual(self.texto("antigravity/memory/napkin_oficial.md"), "servilleta 2\n")
        self.assertIn("AL_DIA", self.act("--check", repo=self.repo))
        self.assertIn("Ya tienes", self.act(repo=self.repo))
        # la skill del usuario sigue siendo suya en la version siguiente
        self.publicar({"almacen/skills/mia/SKILL.md": "otra de Nova\n"}, "3.0")
        self.act(repo=self.repo)
        self.assertEqual(self.texto("antigravity/almacen/skills/mia/SKILL.md"), "la mia\n")

    def test_force_devuelve_lo_oficial_con_copia(self):
        self.usuario()
        self.act("--force", repo=self.repo)
        self.assertEqual(self.texto("antigravity/scripts/igual.py"), "igual = 1\n")
        self.assertEqual((self.copia() / "tus_cambios/antigravity/scripts/igual.py").read_text(encoding="utf-8"), "igual = 'mio'\n")
        self.assertEqual(self.texto("antigravity/memory/tasks.md"), "mis tareas\n")
        self.assertEqual(self.texto("nova_core/nova_hooks_config.json"), '{"modo": "registro"}\n')

    def test_config_sin_tocar_si_se_actualiza(self):
        self.publicar(CAMBIOS_V2, "2.0")
        self.act(repo=self.repo)
        self.assertIn("nuevo", self.texto("nova_core/nova_hooks_config.json"))

    def test_finales_de_linea_no_son_un_retoque(self):
        p = self.gemini / "antigravity/scripts/util.py"
        p.write_bytes(b"u = 1\r\n")
        self.assertIn("AL_DIA", self.act("--check", repo=self.repo))
        self.publicar(CAMBIOS_V2, "2.0")
        self.act(repo=self.repo)
        self.assertFalse((self.copia() / "tus_cambios").exists())

    def test_sin_manifiesto_local_se_reconoce_lo_oficial(self):
        self.publicar(CAMBIOS_V2, "2.0")
        self.act(repo=self.repo)
        self.poner("antigravity/scripts/util.py", "u = 1\n")  # un resto de la 1.0
        (self.gemini / "antigravity/manifest_master.json").unlink()
        shutil.rmtree(self.gemini / "antigravity/backups")
        self.act(repo=self.repo)
        self.assertEqual(self.texto("antigravity/scripts/util.py"), "u = 2\n")
        self.assertFalse((self.copia() / "tus_cambios").exists())

    def test_reglas_sueltas_del_usuario(self):
        self.poner("GEMINI.md", "mis reglas de Gemini CLI\n")
        self.instalar()
        self.assertEqual(self.texto("GEMINI.md"), "mis reglas de Gemini CLI\n")
        self.poner("GEMINI.md", "reglas 1\n")  # la copia oficial vieja si se retira
        self.instalar()
        self.assertFalse((self.gemini / "GEMINI.md").exists())

    def test_cambio_de_mayusculas(self):
        git(self.repo, "mv", "scripts/util.py", "scripts/Util.py")
        self.publicar({}, "2.0")
        self.act(repo=self.repo)
        self.assertEqual(self.texto("antigravity/scripts/Util.py"), "u = 1\n")
        nombres = [p.name for p in (self.gemini / "antigravity/scripts").iterdir() if p.name.lower() == "util.py"]
        self.assertEqual(len(nombres), 1)

    # ---------------------------------------------------------------- cuando algo va mal
    def test_descarga_manipulada_no_cambia_nada(self):
        self.publicar(CAMBIOS_V2, "2.0")
        (self.repo / "nova_core/a.py").write_text("a = 'otra cosa'\n", encoding="utf-8")
        antes = self.foto()
        self.assertIn("huella", self.act(repo=self.repo, codigo=2))
        self.assertEqual(self.foto(), antes)

    def test_descarga_incompleta_no_cambia_nada_y_se_reanuda(self):
        self.publicar(CAMBIOS_V2, "2.0")
        a = self.repo / "nova_core/a.py"
        a.unlink()
        antes = self.foto()
        self.act(repo=self.repo, codigo=2)
        self.assertEqual(self.foto(), antes)
        self.assertTrue((self.gemini / "antigravity/memory/actualizacion_a_medias.json").exists())
        a.write_text("a = 2\n", encoding="utf-8", newline="\n")
        self.act(repo=self.repo)
        self.assertEqual(self.texto("nova_core/a.py"), "a = 2\n")
        self.assertFalse((self.gemini / "antigravity/memory/actualizacion_a_medias.json").exists())

    def test_corte_a_medias(self):
        self.usuario()
        self.publicar(CAMBIOS_V2, "2.0")
        antes = self.foto()
        for n in (1, 3, 6):  # el ultimo, con todo escrito menos lo retirado y el manifiesto
            with self.subTest(archivos=n):
                self.act(repo=self.repo, codigo=9, NOVA_PRUEBAS_CORTE=str(n))
                self.assertNotEqual(self.foto(), antes)  # de verdad se quedo a medias
                self.act("--volver", repo=self.repo)
                self.assertEqual(self.foto(), antes)
        self.act(repo=self.repo, codigo=9, NOVA_PRUEBAS_CORTE="4")
        self.assertIn("RECUPERAR", self.act(repo=self.repo))  # la siguiente ejecucion lo arregla sola
        self.assertEqual(self.texto("antigravity/scripts/util.py"), "u = 2\n")
        self.assertEqual(self.texto("antigravity/almacen/skills/mia/SKILL.md"), "la mia\n")
        self.assertEqual((self.copia() / "tus_cambios/antigravity/scripts/util.py").read_text(encoding="utf-8"), "u = 'mio'\n")

    def test_corte_en_la_instalacion_limpia(self):
        shutil.rmtree(self.gemini)
        self.instalar(codigo=9, NOVA_PRUEBAS_CORTE="5")
        self.instalar()
        self.assertEqual(self.texto("config/GEMINI.md"), "reglas 1\n")

    @unittest.skipUnless(WIN, "solo Windows impide cambiar un archivo abierto")
    def test_archivo_abierto_lo_deja_como_estaba(self):
        self.publicar(CAMBIOS_V2, "2.0")
        antes = self.foto()
        with open(self.gemini / "nova_core/a.py", "rb"):
            self.assertIn("sigue como estaba", self.act(repo=self.repo, codigo=2))
        self.assertEqual(self.foto(), antes)
        self.act(repo=self.repo)

    def test_dos_a_la_vez(self):
        self.publicar(CAMBIOS_V2, "2.0")
        codigo = ("import runpy, sys\nm = runpy.run_path(sys.argv[1])\nwith m['candado']():\n"
                  "    print('listo', flush=True)\n    sys.stdin.read()")
        p = subprocess.Popen([sys.executable, "-c", codigo, str(self.gemini / ACT)], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, env=entorno(self.casa, self.repo))
        try:
            p.stdout.readline()
            self.assertIn("en marcha", self.act(repo=self.repo, codigo=1))
        finally:
            p.communicate()
        self.act(repo=self.repo)

    # ---------------------------------------------------------------- volver atras
    def test_volver_atras(self):
        self.usuario()
        antes = self.foto()
        self.publicar(CAMBIOS_V2, "2.0")
        self.act(repo=self.repo)
        self.publicar({"scripts/util.py": "u = 3\n"}, "3.0")
        self.act(repo=self.repo)
        primera = sorted((self.gemini / "antigravity/backups").glob("backup_previo_*"))[1]  # [0] es la de instalar
        self.poner("antigravity/scripts/util.py", "u = 'despues'\n")
        self.act("--volver", primera.name, repo=self.repo)
        self.assertEqual(self.foto(), antes)
        self.assertEqual(len(list((self.gemini / "antigravity/backups").rglob("editado_despues/antigravity/scripts/util.py"))), 1)
        # el hook no puede volver a actualizar solo, pero si el usuario lo pide, se actualiza
        self.assertIn("PAUSADA", self.act("--check", repo=self.repo))
        self.assertFalse(json.loads(self.texto("antigravity/memory/actualizacion_disponible.json"))["hay"])
        self.act(repo=self.repo)
        self.assertEqual(self.texto("antigravity/scripts/util.py"), "u = 3\n")

    def test_volver_sin_copias(self):
        shutil.rmtree(self.gemini / "antigravity/backups")
        self.assertIn("no hay", self.act("--volver", repo=self.repo, codigo=1))

    # ---------------------------------------------------------------- manifiestos raros
    def test_manifiesto_malicioso(self):
        m = json.loads((self.repo / "manifest_master.json").read_text(encoding="utf-8"))
        base = next(a for a in m["Archivos"] if a["Origen"] == "scripts/util.py")
        for d in ("../fuera.py", "config/../../fuera.py", "C:/fuera.py", "/fuera.py", "config/secrets.env", "config/Hooks.json",
                  "antigravity/memory/tasks.md", "otra/cosa.py", "config\\..\\..\\fuera.py", "config/x./y.py"):
            m["Archivos"].append({**base, "Destino": d})
        (self.repo / "manifest_master.json").write_text(json.dumps(m), encoding="utf-8")
        self.poner("config/secrets.env", "mia\n")
        antes = self.foto()
        self.act(repo=self.repo)
        cambian = {k for k, v in self.foto().items() if antes.get(k) != v}
        self.assertLessEqual(cambian, {"antigravity/manifest_master.json"})
        self.assertEqual([p.name for p in self.casa.iterdir()], [".gemini"])

    def test_no_vuelve_a_una_version_mas_vieja(self):
        f = self.repo / "manifest_master.json"
        m = json.loads(f.read_text(encoding="utf-8"))
        antes = self.foto()
        for viejo in ({**m, "Version": "0.9"}, {"Version": "3.4.4", "Components": m["Components"]}):
            f.write_text(json.dumps(viejo), encoding="utf-8")
            self.assertIn("mas antigua", self.act(repo=self.repo, codigo=1))
            self.assertIn("mas antigua", self.act("--check", repo=self.repo, codigo=1))
        self.assertEqual(self.foto(), antes)

    def test_formato_futuro(self):
        m = json.loads((self.repo / "manifest_master.json").read_text(encoding="utf-8"))
        (self.repo / "manifest_master.json").write_text(json.dumps({**m, "Formato": 99}), encoding="utf-8")
        self.assertIn("instalador oficial", self.act(repo=self.repo, codigo=2))


if __name__ == "__main__":
    unittest.main()
