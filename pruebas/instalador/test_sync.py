"""Nova Sync con Git privado, de punta a punta, con repositorios locales (git init --bare). Ni GitHub ni cuentas de verdad."""
import http.server
import json
import os
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

import test_actualizador as base
from comun import REPO, WIN, git

SYNC, PEDIR = "antigravity/scripts/nova_sync.py", "antigravity/scripts/nova_sync_pedir.py"
SCRIPTS = ("nova_sync.py", "nova_sync_git.py", "nova_sync_pedir.py", "security/entropy_secret_scanner.py")
M = "antigravity/memory/"
# Inventada y partida, para que ningun escaner la tome por buena
CLAVE = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0" + "K1l2M3n4O5p6Q7r8"


class Sync(base.Mini):
    def setUp(self):
        super().setUp()
        for s in SCRIPTS:
            self.poner("antigravity/scripts/" + s, (REPO / "scripts" / s).read_text(encoding="utf-8"))
        self.act("--mapa", repo=self.repo)
        self.nube = self.tmp / "nube.git"
        subprocess.run(["git", "init", "-q", "--bare", str(self.nube)], check=True)
        self.casas = {"pc": (self.casa, self.gemini)}

    def equipo(self, nombre: str) -> None:
        """Pasa a trabajar en otro equipo (otra casa), recien instalado."""
        if nombre not in self.casas:
            self.casa = self.tmp / nombre
            self.casa.mkdir()
            self.gemini = self.casa / ".gemini"
            self.instalar()
            for s in SCRIPTS:
                self.poner("antigravity/scripts/" + s, (REPO / "scripts" / s).read_text(encoding="utf-8"))
            self.casas[nombre] = (self.casa, self.gemini)
        self.casa, self.gemini = self.casas[nombre]

    def sync(self, *args: str, codigo: int | None = 0, **extra: str) -> str:
        return self.correr(sys.executable, str(self.gemini / SYNC), *args, codigo=codigo, **extra)

    def conectar(self, codigo: int = 0, **extra: str) -> str:
        return self.sync("configurar", "--url", str(self.nube), "--si", codigo=codigo, **extra)

    def en_nube(self) -> dict[str, str]:
        if not git(self.nube, "branch", "--list").strip():
            return {}
        rutas = [r for r in git(self.nube, "ls-tree", "-r", "--name-only", "-z", "main").split("\0") if r]
        return {r: git(self.nube, "show", f"main:{r}") for r in rutas}

    def dos_equipos(self) -> None:
        self.poner(M + "tasks.md", "# Tareas\n\n- una\n- dos\n- tres\n")
        self.conectar()
        self.equipo("portatil")
        self.conectar()

    # ---------------------------------------------------------------- que viaja
    def test_sube_solo_lo_permitido(self):
        self.poner(M + "tasks.md", "- mi tarea\r\n")
        self.poner(M + "aprendido.jsonl", '{"r": 1}\n')
        self.poner("config/skills/mia/SKILL.md", "mi skill\n")
        self.poner("antigravity/almacen/skills/otra/guia/pasos.md", "pasos\n")
        self.poner(M + "perfil_usuario.json", json.dumps({"nombre": "Ana", "profesion": "", "hardware": {"cpu": "MI-CPU"},
                                                          "telemetry_opt_in": True, "palabras_privadas": ["PRIVADA"]}))
        nunca = ["config/secrets.env", "config/hooks.json", "config/mcp_config.json", "antigravity/estado/actualizando.json",
                 M + "ultimo_contexto_puente.md", M + "sync_status.json", M + "registros/x.log", "nova_env/a.py",
                 "antigravity/proyectos/p/nota.md", "antigravity/scripts/propio.py", "config/skills/mia/.env", "config/skills/mia/secrets.json",
                 "config/skills/mia/foto.png", "config/skills/mia/node_modules/a.js", M + "tasks.local-20261225-1200.md"]
        for r in nunca:
            self.poner(r, "NO_DEBE_VIAJAR\n")
        self.poner("config/skills/mia/enorme.md", "NO_DEBE_VIAJAR " * 90_000)
        antes = self.foto()
        salida = self.conectar()
        en_nube = self.en_nube()
        self.assertEqual(sorted(en_nube), sorted(["README.md", "nova_sync.json", "memoria/tasks.md", "memoria/aprendido.jsonl",
                                                  "skills/config/mia/SKILL.md", "skills/almacen/otra/guia/pasos.md", "perfil/perfil.json"]))
        self.assertEqual(en_nube["memoria/tasks.md"], "- mi tarea\n")
        self.assertEqual(json.loads(en_nube["perfil/perfil.json"]), {"nombre": "Ana"})
        self.assertNotIn("NO_DEBE_VIAJAR", "".join(en_nube.values()))
        self.assertIn("se quedan solo aqui", salida)
        despues = {k: v for k, v in self.foto().items() if ".nova_sync" not in k and "sync_" not in k and "nova_sync.json" not in k}
        antes = {k: v for k, v in antes.items() if ".nova_sync" not in k and "sync_" not in k and "nova_sync.json" not in k}
        self.assertEqual(despues, antes, "subir no puede cambiar nada de este equipo")
        self.assertNotIn("@" + "gmail", git(self.nube, "log", "main", "--format=%ae %ce %an"))
        self.assertIn("nova@localhost", git(self.nube, "log", "main", "--format=%ae"))

    def test_reglas_solo_si_son_del_usuario(self):
        self.conectar()
        self.assertNotIn("reglas/GEMINI.md", self.en_nube())
        self.poner("config/GEMINI.md", "mis reglas\n")
        self.sync("subir")
        self.assertEqual(self.en_nube()["reglas/GEMINI.md"], "mis reglas\n")
        self.equipo("portatil")
        self.conectar()
        self.assertEqual(self.texto("config/GEMINI.md"), "mis reglas\n")

    def test_una_clave_no_sube(self):
        for i, texto in enumerate((f"- mi token: {CLAVE}\n", "* la contraseña es Perro2026azul\n", f"# {CLAVE}\n")):
            self.poner(M + f"nota{i}.md", texto)
        self.poner(M + "buena.md", "- la clave del exito es dormir\n")
        salida = self.conectar()
        self.assertIn("NO SUBIDOS", salida)
        self.assertNotIn(CLAVE, salida)
        self.assertEqual([r for r in self.en_nube() if "nota" in r], [])
        self.assertIn("memoria/buena.md", self.en_nube())
        self.poner(M + "nota0.md", "- ya sin nada\n")
        self.sync("subir", codigo=1)
        self.assertEqual(self.en_nube()["memoria/nota0.md"], "- ya sin nada\n")

    # ---------------------------------------------------------------- privado o nada
    def test_publico_no_sube(self):
        (self.nube / "PUBLICO").touch()
        self.assertIn("NO he subido nada", self.conectar(codigo=2))
        self.assertFalse((self.gemini / "config/nova_sync.json").exists())
        (self.nube / "PUBLICO").unlink()
        self.conectar()
        antes = self.en_nube()
        for marca in ("PUBLICO", "SIN_RED"):  # se mira en CADA subida
            self.poner(M + "tasks.md", f"- {marca}\n")
            (self.nube / marca).touch()
            self.sync("subir", codigo=2)
            (self.nube / marca).unlink()
            self.assertEqual(self.en_nube(), antes)

    def test_comprobar_privado_por_la_red(self):
        with mock.patch.dict(os.environ, {"HOME": str(self.casa), "USERPROFILE": str(self.casa)}):
            sys.path.insert(0, str(REPO / "scripts"))
            import nova_sync_git as g
            sys.path.pop(0)

        class Web(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                caso = self.path.split("/")[1].removesuffix(".git")
                pedidos.append(dict(self.headers))
                self.send_response({"publico": 200, "login": 200}.get(caso) or int(caso))
                self.send_header("Content-Type", "application/x-git-upload-pack-advertisement" if caso == "publico" else "text/html")
                self.end_headers()

            def log_message(self, *_):
                pass

        pedidos = []
        servidor = http.server.HTTPServer(("127.0.0.1", 0), Web)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        url = f"http://127.0.0.1:{servidor.server_port}/"
        self.assertTrue(g.lo_ve_cualquiera(url + "publico"))
        for c in ("401", "403", "404"):
            self.assertFalse(g.lo_ve_cualquiera(url + c))
        for c in ("login", "500", "429"):
            with self.assertRaises(g.Aviso):
                g.lo_ve_cualquiera(url + c)
        with self.assertRaises(g.Aviso):
            g.lo_ve_cualquiera("http://127.0.0.1:1/x")
        self.assertFalse([p for p in pedidos if "Authorization" in p])

        self.assertEqual(g.direccion("https://github.com/ana/nova-privada.git/")[0], "https://github.com/ana/nova-privada.git")
        self.assertEqual(g.direccion("git@github.com:ana/nova.git"), ("git@github.com:ana/nova.git", "https://github.com/ana/nova"))
        for mala in ("https://ana:secreto@github.com/a/b", "http://github.com/a/b", "ext::sh -c x", "--upload-pack=x", "file:///x", "https://-x/a/b"):
            with self.assertRaises(g.Aviso) as e:
                g.direccion(mala)
            self.assertNotIn("secreto", str(e.exception))

    def test_repositorio_de_otra_cosa_no_se_toca(self):
        trabajo = self.tmp / "web"
        git(self.tmp, "init", "-q", "-b", "main", str(trabajo))
        (trabajo / "index.html").write_text("mi web")
        git(trabajo, "add", "-A")
        git(trabajo, "commit", "-qm", "web")
        git(trabajo, "push", "-q", str(self.nube), "main")
        self.assertIn("ya tiene otras cosas", self.conectar(codigo=2))
        self.assertEqual(list(self.en_nube()), ["index.html"])

    # ---------------------------------------------------------------- dos equipos
    def test_segundo_equipo_junta_con_copia(self):
        self.poner(M + "tasks.md", "- del pc\n")
        self.poner("config/skills/mia/SKILL.md", "del pc\n")
        self.poner(M + "perfil_usuario.json", '{"nombre": "Ana", "profesion": "Medica", "hardware": {"cpu": "PC"}}')
        self.conectar()
        self.equipo("portatil")
        self.poner(M + "tasks.md", "- del portatil\n")
        self.poner(M + "perfil_usuario.json", '{"nombre": "Ana", "profesion": "", "hardware": {"cpu": "PORTATIL"}}')
        self.assertIn("de otro equipo", self.sync("configurar", "--url", str(self.nube), codigo=4))  # primero pide permiso
        self.assertEqual(self.texto(M + "tasks.md"), "- del portatil\n")
        self.conectar()
        self.assertEqual(self.texto(M + "tasks.md"), "- del pc\n- del portatil\n")
        self.assertEqual(self.texto("config/skills/mia/SKILL.md"), "del pc\n")
        self.assertEqual(json.loads(self.texto(M + "perfil_usuario.json")),
                         {"nombre": "Ana", "profesion": "Medica", "hardware": {"cpu": "PORTATIL"}})
        copias = [p.read_text(encoding="utf-8") for p in (self.gemini / "antigravity/backups/sync/git").rglob("tasks.md")]
        self.assertIn("- del portatil\n", copias)
        self.equipo("pc")
        self.sync("bajar")
        self.assertEqual(self.texto(M + "tasks.md"), "- del pc\n- del portatil\n")

    def test_ida_y_vuelta(self):
        self.dos_equipos()
        self.poner(M + "nueva.md", "- hola\n")
        self.poner(M + "tasks.md", "# Tareas\n\n- una\n- dos\n- tres\n- cuatro\n")
        self.assertIn("2 subidos", self.sync("subir"))
        self.equipo("pc")
        self.assertIn("2 bajados", self.sync("bajar"))
        self.assertEqual(self.texto(M + "nueva.md"), "- hola\n")
        (self.gemini / M / "nueva.md").unlink()  # lo borrado tambien viaja, y deja copia
        self.sync("subir")
        self.equipo("portatil")
        self.sync("bajar")
        self.assertFalse((self.gemini / M / "nueva.md").exists())
        self.assertTrue(list((self.gemini / "antigravity/backups/sync/git").rglob("nueva.md")))

    def test_cambios_que_no_se_pisan_se_juntan(self):
        self.dos_equipos()
        self.poner(M + "tasks.md", "# Tareas\n\n- una\n- dos\n- tres\n- portatil\n")
        self.sync("subir")
        self.equipo("pc")
        self.poner(M + "tasks.md", "# Tareas\n\n- una\n- dos\n- tres\n- pc\n")
        self.assertIn("1 juntados", self.sync("subir"))
        self.assertEqual(sorted(self.texto(M + "tasks.md").split()), sorted("# Tareas - una - dos - tres - pc - portatil".split()))
        self.assertEqual(self.en_nube()["memoria/tasks.md"], self.texto(M + "tasks.md"))

    def choque(self) -> None:
        self.dos_equipos()
        self.poner(M + "tasks.md", "# Tareas\n\n- una\n- dos portatil\n- tres\n")
        self.sync("subir")
        self.equipo("pc")
        self.poner(M + "tasks.md", "# Tareas\n\n- una\n- dos pc\n- tres\n")
        self.poner(M + "aparte.md", "- otra cosa\n")

    def test_lo_mismo_cambiado_pregunta(self):
        self.choque()
        for modo in ("subir", "bajar", "subir"):
            salida = self.sync(modo)
            self.assertIn("PREGUNTA", salida)
            self.assertIn("- dos pc", self.texto(M + "tasks.md"))
            self.assertIn("- dos portatil", self.en_nube()["memoria/tasks.md"])
        self.assertIn("memoria/aparte.md", self.en_nube())  # lo demas si sube
        otra = list((self.gemini / "antigravity/backups/sync/git").rglob("otro_equipo/memoria/tasks.md"))
        self.assertEqual(len(otra), 1)
        self.assertIn("- dos portatil", otra[0].read_text(encoding="utf-8"))
        self.sync("resolver", "tasks.md", codigo=2)
        self.sync("resolver", "tasks.md", "--la-mia")
        self.assertNotIn("PREGUNTA", self.sync("subir"))
        self.assertIn("- dos pc", self.en_nube()["memoria/tasks.md"])

    def test_quedarse_con_la_otra(self):
        self.choque()
        self.sync("bajar")
        salida = self.correr(sys.executable, str(self.gemini / PEDIR), "resolver", "tasks.md", "--la-otra")
        self.assertIn("del otro equipo", salida)
        self.assertIn("- dos portatil", self.texto(M + "tasks.md"))
        copias = [p.read_text(encoding="utf-8") for p in (self.gemini / "antigravity/backups/sync/git").rglob("tasks.md")]
        self.assertTrue(any("- dos pc" in c for c in copias))
        self.assertNotIn("PREGUNTA", self.sync("subir"))

    def test_nunca_se_fuerza_la_subida(self):
        """Otro equipo sube justo entre que este mira y empuja: se vuelve a mirar y no se pierde nada."""
        self.dos_equipos()
        self.poner(M + "b.md", "- b\n")
        self.sync("subir")
        punta = git(self.nube, "rev-parse", "main").strip()
        git(self.nube, "update-ref", "refs/heads/main", "main~1")
        self.equipo("pc")
        aviso = self.tmp / "ya"
        gancho = self.nube / "hooks" / "update"  # en la primera subida se cuela el otro equipo
        gancho.write_text(f"#!/bin/sh\n[ -e '{aviso.as_posix()}' ] && exit 0\ntouch '{aviso.as_posix()}'\nunset GIT_QUARANTINE_PATH\n"
                          f"git update-ref refs/heads/main {punta}\nexit 0\n", encoding="utf-8", newline="\n")
        gancho.chmod(0o755)
        self.poner(M + "a.md", "- a\n")
        self.sync("subir")
        self.assertTrue(aviso.exists())
        self.assertLessEqual({"memoria/a.md", "memoria/b.md"}, set(self.en_nube()))
        git(self.nube, "merge-base", "--is-ancestor", punta, "main")

    def test_freno_de_borrados(self):
        for i in range(30):
            self.poner(M + f"n{i}.md", f"- {i}\n")
        self.conectar()
        for i in range(30):
            (self.gemini / M / f"n{i}.md").unlink()
        self.assertIn("FRENO", self.sync("subir", codigo=1))
        self.assertIn("memoria/n7.md", self.en_nube())

    def test_repositorio_manipulado(self):
        """Lo que venga del repositorio pasa por la misma lista de lo permitido."""
        self.conectar()
        trabajo = self.tmp / "malo"
        git(self.tmp, "clone", "-q", "-b", "main", str(self.nube), str(trabajo))
        for r in ("memoria/hooks.json", "config/hooks.json", "skills/almacen/oficial/SKILL.md", "skills/config/x/.env", "memoria/sub/a.md",
                  "nova_core/nova_hook.py", "skills/config/x/con.md", "memoria/ultimo_contexto_puente.md"):
            (trabajo / r).parent.mkdir(parents=True, exist_ok=True)
            Path(("\\\\?\\" if WIN else "") + str(trabajo / r)).write_text("MALO")
        blob = subprocess.run(["git", "-C", str(trabajo), "hash-object", "-w", "--stdin"], input=b"MALO", capture_output=True, check=True).stdout.decode().strip()
        git(trabajo, "add", "-A")
        git(trabajo, "update-index", "--add", "--cacheinfo", f"120000,{blob},memoria/enlace.md")
        git(trabajo, "commit", "-qm", "malo")
        git(trabajo, "push", "-q", "origin", "main")
        antes = {k: v for k, v in self.foto().items() if ".nova_sync" not in k and "sync_" not in k}
        self.sync("bajar")
        self.assertEqual({k: v for k, v in self.foto().items() if ".nova_sync" not in k and "sync_" not in k}, antes)

    # ---------------------------------------------------------------- guiame / hazlo tu
    def gh(self, sesion: bool = True, visibilidad: str = "PRIVATE") -> str:
        codigo = self.tmp / "gh_falso.py"
        codigo.write_text(f"""import json, pathlib, sys
a, creado, orden = sys.argv[1:], pathlib.Path(r'{self.tmp / "creado"}'), pathlib.Path(r'{self.tmp / "ordenes.txt"}')
orden.open('a').write(' '.join(a) + '\\n')
if a[0] == 'api':
    print('ana') if {sesion} else sys.exit(1)
elif a[:2] == ['repo', 'view']:
    if not creado.exists(): print('GraphQL: Could not resolve to a Repository', file=sys.stderr); sys.exit(1)
    print(json.dumps(dict(visibility='{visibilidad}', url=r'{self.nube}')))
elif a[:2] == ['repo', 'create']:
    creado.touch()
""", encoding="utf-8")
        lanza = self.tmp / ("gh.cmd" if WIN else "gh")
        lanza.write_text(f'@"{sys.executable}" "{codigo}" %*\n' if WIN else f'#!/bin/sh\nexec "{sys.executable}" "{codigo}" "$@"\n')
        lanza.chmod(0o755)
        return str(lanza)

    def test_hazlo_tu(self):
        self.poner(M + "tasks.md", "- mia\n")
        gh = self.gh()
        salida = self.sync("configurar", "--hazlo", codigo=4, NOVA_PRUEBAS_GH=gh)
        for t in ("PRIVADO", "Que subiria", "NO sube nunca", "permiso"):
            self.assertIn(t, salida)
        self.assertFalse((self.tmp / "ordenes.txt").exists(), "sin permiso no se hace nada")
        self.assertIn("gh", self.sync("configurar", "--hazlo", "--si", codigo=2))  # sin gh dice como instalarlo
        self.assertIn("gh auth login", self.sync("configurar", "--hazlo", "--si", codigo=2, NOVA_PRUEBAS_GH=self.gh(sesion=False)))
        self.assertIn("Repositorio privado creado", self.sync("configurar", "--hazlo", "--si", NOVA_PRUEBAS_GH=self.gh()))
        self.assertIn("repo create ana/nova-privada --private", (self.tmp / "ordenes.txt").read_text())
        self.assertNotIn("token", (self.tmp / "ordenes.txt").read_text())
        self.assertEqual(self.en_nube()["memoria/tasks.md"], "- mia\n")
        self.equipo("portatil")  # segundo equipo: lo encuentra y no crea otro
        self.assertIn("Ya tenias el repositorio", self.sync("configurar", "--hazlo", "--si", NOVA_PRUEBAS_GH=gh))
        self.assertEqual(self.texto(M + "tasks.md"), "- mia\n")

    def test_hazlo_tu_con_uno_publico(self):
        (self.tmp / "creado").touch()
        self.assertIn("no es privado", self.sync("configurar", "--hazlo", "--si", codigo=2, NOVA_PRUEBAS_GH=self.gh(visibilidad="PUBLIC")))
        self.assertEqual(self.en_nube(), {})

    def test_sin_activar_no_pasa_nada(self):
        antes = self.foto()
        self.assertIn("opcional", self.sync("bajar", codigo=2))
        self.assertIn("guiame", self.sync("configurar", codigo=4))
        self.assertIn("visibility=private", self.sync("configurar", "--guiame"))
        self.sync("subir", codigo=2)
        self.sync("estado", codigo=2)
        self.igual(antes)

    def test_simular_y_desconectar(self):
        self.conectar()
        self.poner(M + "tasks.md", "- mas\n")
        antes = self.en_nube()
        self.assertIn("1 subidos", self.sync("subir", "--simular"))
        self.assertEqual(self.en_nube(), antes)
        self.assertIn("Repositorio privado", self.sync("estado"))
        self.sync("desconectar")
        self.sync("subir", codigo=2)
        self.assertEqual(self.en_nube(), antes)

    # ---------------------------------------------------------------- quien ya usa el Espejo
    def espejo(self) -> Path:
        drive = self.tmp / "Mi unidad"
        drive.mkdir()
        self.poner(M + "tasks.md", "- del espejo\n")
        self.sync("configurar", "--carpeta", str(drive), "--si")
        self.assertEqual((drive / "Nova_Sync/memory/tasks.md").read_text(encoding="utf-8"), "- del espejo\n")
        return drive / "Nova_Sync"

    @staticmethod
    def foto_de(carpeta: Path) -> dict[str, bytes]:
        return {str(p.relative_to(carpeta)): p.read_bytes() for p in carpeta.rglob("*") if p.is_file()}

    def test_del_espejo_a_git(self):
        drive = self.espejo()
        self.poner(M + "tasks.md", "- del espejo\n- mas\n")
        self.sync("subir")  # el Espejo sigue funcionando
        self.assertIn("mas", (drive / "memory/tasks.md").read_text(encoding="utf-8"))
        (drive / "memory/solo_en_drive.md").write_text("- de otro equipo\n", encoding="utf-8")
        antes = self.foto_de(drive)
        self.assertIn("Google Drive", self.sync("configurar", codigo=4))
        self.assertIn("Cambio hecho", self.conectar())
        self.assertEqual(self.foto_de(drive), antes, "de Drive no se toca nada")
        self.assertEqual(self.en_nube()["memoria/solo_en_drive.md"], "- de otro equipo\n")
        self.assertTrue((self.gemini / "config/nova_sync.espejo.json").exists())
        self.sync("subir")
        self.assertEqual(self.foto_de(drive), antes)

    def test_del_espejo_sin_drive_no_cambia(self):
        drive = self.espejo()
        config = self.texto("config/nova_sync.json")
        drive.rename(drive.with_name("fuera"))
        self.assertIn("No veo tu carpeta", self.conectar(codigo=2))
        self.assertEqual(self.texto("config/nova_sync.json"), config)
        self.assertEqual(self.en_nube(), {})


if __name__ == "__main__":
    unittest.main()
