"""Tests (unittest, sin red, sin depender de gitleaks/osv-scanner) de arquitectura.py y revisor_construccion.py.

Los proyectos de ejemplo (flet_malo, flet_limpio, flet_empezado) se GENERAN en una carpeta temporal: no hay secretos
falsos en el repo. El revisor se lanza siempre con externas=False (como --sin-externas).

Ejecutar:  python test_construccion.py   (o: python -m unittest test_construccion -v)
"""
from __future__ import annotations

import configparser
import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(AQUI / "ejemplos"))

import arquitectura  # noqa: E402
import generar_ejemplos as ej  # noqa: E402
import generar_laravel as gl  # noqa: E402
import matriz_niveles as MN  # noqa: E402
import revisor_construccion as rc  # noqa: E402


def leer_ini(ruta: Path) -> configparser.ConfigParser:
    cfg = configparser.ConfigParser(interpolation=None, delimiters=("=",), allow_no_value=True)
    cfg.read(ruta, encoding="utf-8")
    return cfg


def silencio(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = fn(*a, **k)
    return r, buf.getvalue()


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="test_construccion_"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def carpeta(self, nombre: str) -> Path:
        p = self.tmp / nombre
        if p.exists():
            shutil.rmtree(p)
        p.mkdir(parents=True)
        return p


# ======================================================================================= arquitectura.py
class TestArquitectura(Base):
    def lanzar(self, carpeta: Path, resp: dict, *extra: str):
        f = carpeta / "r.json"
        f.write_text(json.dumps(resp), encoding="utf-8")
        r, out = silencio(arquitectura.main, [str(carpeta), "--respuestas", str(f), *extra])
        f.unlink()
        self.assertEqual(r, 0)
        return out

    PANEL = {"datos": "pedidos, clientes", "usuarios": ["admin", "operario"], "pagos": "no", "datos_personales": "si",
             "mantiene": "el usuario", "despliegue": "escritorio", "equipos": 1, "escalado_distinto": "no",
             "dominios": ["pedidos", "clientes", "inventario"]}

    def test_monolito_modular_para_panel_con_usuarios(self):
        c = self.carpeta("panel")
        (c / "panel_pedidos").mkdir()
        (c / "panel_pedidos" / "__init__.py").write_text("")
        self.lanzar(c, self.PANEL)
        md = (c / "ARQUITECTURA.md").read_text(encoding="utf-8")
        self.assertIn("## ADR-001: Monolito modular", md)
        self.assertIn("Estado: propuesta", md)
        self.assertIn("Vamos a usar **un monolito modular**", md)
        self.assertIn("| `panel_pedidos.ui` |", md)
        self.assertIn("variables de entorno", md)
        self.assertIn(".env", md)
        self.assertNotIn("Preguntas sin responder", md)  # todo respondido
        cfg = leer_ini(c / ".importlinter")
        self.assertEqual(cfg["importlinter"]["root_package"], "panel_pedidos")
        capas = cfg["importlinter:contract:capas"]
        self.assertEqual(capas["type"], "layers")
        self.assertEqual([x.strip() for x in capas["layers"].split()],
                         ["panel_pedidos.ui", "panel_pedidos.servicios", "panel_pedidos.datos", "panel_pedidos.config"])
        self.assertEqual(cfg["importlinter:contract:ui-no-salta-servicios"]["type"], "forbidden")
        ind = cfg["importlinter:contract:dominios-servicios"]
        self.assertEqual(ind["type"], "independence")
        self.assertIn("panel_pedidos.servicios.inventario", ind["modules"])

    def test_simple_para_un_script(self):
        c = self.carpeta("script")
        self.lanzar(c, {"datos": "ninguno", "usuarios": "no", "pagos": "no", "datos_personales": "no", "dominios": ["conversion"]},
                    "--nombre", "convertidor")
        md = (c / "ARQUITECTURA.md").read_text(encoding="utf-8")
        self.assertIn("Estructura simple por capas", md)
        cfg = leer_ini(c / ".importlinter")
        capas = cfg["importlinter:contract:capas"]["layers"].split()
        self.assertEqual(capas, ["convertidor.ui", "convertidor.servicios", "convertidor.config"])
        self.assertFalse(cfg.has_section("importlinter:contract:ui-no-salta-servicios"))

    def test_servicios_solo_con_justificacion(self):
        c = self.carpeta("serv_si")
        self.lanzar(c, {"equipos": 3, "escalado_distinto": "si", "dominios": ["pagos", "catalogo"], "usuarios": "si", "datos": "x"},
                    "--nombre", "tienda")
        md = (c / "ARQUITECTURA.md").read_text(encoding="utf-8")
        self.assertIn("Servicios separados por dominio", md)
        self.assertIn("MicroservicePremium", md)
        self.assertIn("3 equipos", md)
        self.assertEqual(leer_ini(c / ".importlinter")["importlinter:contract:servicios-independientes"]["type"], "independence")
        # equipos sin escalado distinto -> NO servicios
        c2 = self.carpeta("serv_no")
        self.lanzar(c2, {"equipos": 4, "escalado_distinto": "no", "dominios": ["a", "b"], "usuarios": "si", "datos": "x"})
        md2 = (c2 / "ARQUITECTURA.md").read_text(encoding="utf-8")
        self.assertIn("monolito modular", md2)
        self.assertIn("no se justifican", md2)
        # escalado distinto pero un solo equipo -> NO servicios
        c3 = self.carpeta("serv_no2")
        self.lanzar(c3, {"equipos": 1, "escalado_distinto": "si", "dominios": ["a", "b"], "usuarios": "si", "datos": "x"})
        self.assertNotIn("Servicios separados", (c3 / "ARQUITECTURA.md").read_text(encoding="utf-8"))

    def test_sin_datos_no_inventa_y_pregunta(self):
        c = self.carpeta("vacio")
        self.lanzar(c, {})
        md = (c / "ARQUITECTURA.md").read_text(encoding="utf-8")
        self.assertIn("monolito modular", md.lower())
        self.assertIn("Preguntas sin responder", md)
        self.assertIn("Que datos guarda", md)

    def test_no_pisa_arquitectura_ni_borra_adr(self):
        c = self.carpeta("nopisa")
        (c / "ARQUITECTURA.md").write_text("# Arquitectura\n\n## ADR-001: Decision vieja\n\nEstado: aceptada\nTEXTO_VIEJO\n", encoding="utf-8")
        self.lanzar(c, self.PANEL)
        md = (c / "ARQUITECTURA.md").read_text(encoding="utf-8")
        self.assertIn("TEXTO_VIEJO", md)
        self.assertIn("## ADR-002: Monolito modular", md)
        self.lanzar(c, self.PANEL)  # idempotente: no repite el mismo ADR
        self.assertEqual((c / "ARQUITECTURA.md").read_text(encoding="utf-8").count("## ADR-002"), 1)
        self.assertNotIn("ADR-003", (c / "ARQUITECTURA.md").read_text(encoding="utf-8"))
        # --forzar: sustituye pero guarda copia en _backups
        self.lanzar(c, self.PANEL, "--forzar")
        self.assertNotIn("TEXTO_VIEJO", (c / "ARQUITECTURA.md").read_text(encoding="utf-8"))
        copias = list((c / "_backups").glob("ARQUITECTURA.md.*.bak"))
        self.assertTrue(copias)
        self.assertIn("TEXTO_VIEJO", copias[0].read_text(encoding="utf-8"))

    def test_js_genera_dependency_cruiser(self):
        c = self.carpeta("web")
        (c / "package.json").write_text("{}", encoding="utf-8")
        self.lanzar(c, self.PANEL)
        txt = (c / ".dependency-cruiser.cjs").read_text(encoding="utf-8")
        self.assertIn("forbidden", txt)
        self.assertIn("ui-no-datos", txt)
        self.assertIn("pedidos-no-clientes", txt)
        self.assertFalse((c / ".importlinter").exists())

    def test_existente_describe_estado_actual(self):
        c = ej.generar_flet_empezado(self.carpeta("emp1"))
        r, out = silencio(arquitectura.main, ["--existente", str(c)])
        self.assertEqual(r, 0)
        md = (c / "ARQUITECTURA.md").read_text(encoding="utf-8")
        self.assertIn("ADR-001: estado actual (diagnostico)", md)
        for sec in ("Capas y modulos detectados", "Quien importa a quien", "Deuda conocida", "Recomendaciones (priorizadas)",
                    "Donde estan los datos sensibles"):
            self.assertIn(sec, md)
        self.assertIn("Prioridad alta", md)
        self.assertIn("Flet", md)
        self.assertIn("gestor.services.pedidos", md)  # deuda: servicio que importa una vista
        self.assertIn("gestor.views.clientes_view", md)  # deuda: vista que salta a datos
        self.assertIn("gestor/views/admin/", md)  # recomienda donde poner el panel nuevo, con los nombres REALES
        cfg = leer_ini(c / ".importlinter")
        capas = cfg["importlinter:contract:capas"]
        self.assertEqual(capas["layers"].split(), ["gestor.views", "gestor.services", "gestor.db", "gestor.settings"])
        self.assertIn("gestor.services.pedidos -> gestor.views.home", capas["ignore_imports"])
        self.assertIn("gestor.views.clientes_view -> gestor.db.clientes_repo",
                      cfg["importlinter:contract:ui-no-salta-servicios"]["ignore_imports"])

    def test_existente_no_pisa_y_tolera_todo_en_main(self):
        c = self.carpeta("emp2")
        (c / "main.py").write_text("import os\nimport sqlite3\nimport flet as ft\nTOKEN = os.getenv('X')\n", encoding="utf-8")
        (c / "ARQUITECTURA.md").write_text("# A\n\n## ADR-001: Algo previo\n\nPREVIO\n", encoding="utf-8")
        r, _ = silencio(arquitectura.main, ["--existente", str(c)])
        self.assertEqual(r, 0)
        md = (c / "ARQUITECTURA.md").read_text(encoding="utf-8")
        self.assertIn("PREVIO", md)
        self.assertIn("## ADR-002: estado actual (diagnostico)", md)
        self.assertIn("ninguna (todo en archivos sueltos)", md)


# ======================================================================================= revisor
class TestRevisor(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.malo = ej.generar_flet_malo(cls.tmp / "flet_malo")
        cls.limpio = ej.generar_flet_limpio(cls.tmp / "flet_limpio")
        cls.rev_malo = rc.revisar(cls.malo, externas=False)
        cls.rev_limpio = rc.revisar(cls.limpio, externas=False)

    def pares(self, rev):
        return {(h.regla, h.grado) for h in rev.hallazgos}

    def test_malo_encuentra_todos_los_fallos_sembrados_con_su_grado(self):
        esperados = {
            ("SECRETO", "BLOQUEA"), ("ENV_SIN_IGNORAR", "BLOQUEA"), ("PREFIJO_PUBLICO", "BLOQUEA"),
            ("FIREBASE_ABIERTO", "BLOQUEA"), ("SERVICE_ROLE_CLIENTE", "BLOQUEA"), ("SUPABASE_SIN_RLS", "BLOQUEA"),
            ("LOG_SECRETO", "BLOQUEA"), ("LOG_SECRETO", "AVISA"), ("CAPAS", "AVISA"), ("LOCKFILE", "AVISA"),
            ("DEPENDENCIAS", "AVISA"), ("SIN_ARQUITECTURA", "AVISA"), ("SECRETO_HISTORIAL", "AVISA"),
            # reglas de los niveles de pentest
            ("DEBUG_ACTIVO", "AVISA"), ("SRI_CDN", "AVISA"), ("SQL_CONCATENADO", "AVISA"), ("SIN_RATE_LIMIT", "AVISA"),
            ("SIN_CABECERAS", "AVISA"), ("SIN_TEST_PERMISOS", "AVISA"), ("SIN_BACKUP", "AVISA"),
            ("ACTIONS_INSEGURAS", "AVISA"), ("DOCKER_INSEGURO", "AVISA"),
        }
        faltan = esperados - self.pares(self.rev_malo)
        self.assertFalse(faltan, f"no detectados: {faltan}")

    def test_malo_detalles(self):
        hs = self.rev_malo.hallazgos
        def donde(regla, archivo):
            return [h for h in hs if h.regla == regla and h.archivo == archivo]
        self.assertTrue(donde("CAPAS", "panel_pedidos/ui/vista_pedidos.py")[0].mensaje.find("datos") > 0)
        self.assertEqual(donde("SERVICE_ROLE_CLIENTE", "web/app.js")[0].grado, "BLOQUEA")
        self.assertTrue(donde("SUPABASE_SIN_RLS", "supabase/migrations/001_pedidos.sql"))
        self.assertEqual(donde("DEBUG_ACTIVO", "panel_pedidos/api/servidor.py")[0].linea, 7)
        self.assertEqual(len([h for h in hs if h.regla == "DOCKER_INSEGURO"]), 3)
        self.assertEqual(self.rev_malo.n_bloquea(), 7)

    def test_limpio_sin_bloquea_y_sin_avisos_de_las_reglas_nuevas(self):
        self.assertEqual(self.rev_limpio.n_bloquea(), 0)
        nuevas = {"DEBUG_ACTIVO", "SRI_CDN", "SQL_CONCATENADO", "SIN_RATE_LIMIT", "SIN_CABECERAS", "SIN_TEST_PERMISOS",
                  "SIN_BACKUP", "ACTIONS_INSEGURAS", "DOCKER_INSEGURO", "CAPAS", "LOCKFILE", "SIN_ARQUITECTURA", "LOG_SECRETO",
                  "SECRETO", "ENV_SIN_IGNORAR", "SUPABASE_SIN_RLS", "HASH_DEBIL", "TRAZA_AL_CLIENTE", "CORS_ABIERTO",
                  "ESCUCHA_TODAS", "LOGIN_SIN_LIMITE"}
        sucias = [h for h in self.rev_limpio.hallazgos if h.regla in nuevas]
        self.assertEqual(sucias, [], [(h.regla, h.archivo, h.mensaje) for h in sucias])
        # lo unico que queda es lo que no se pudo comprobar sin herramientas externas
        self.assertEqual({h.regla for h in self.rev_limpio.hallazgos}, {"DEPENDENCIAS", "SECRETO_HISTORIAL"})
        self.assertTrue((self.limpio / "ARQUITECTURA.md").exists())
        self.assertTrue((self.limpio / ".importlinter").exists())

    def test_nunca_da_por_bueno_lo_que_no_pudo_comprobar(self):
        self.assertIn("DEPENDENCIAS", self.rev_limpio.no_comprobado)
        tabla = {f["nivel"]: f for f in self.rev_limpio.cobertura()}
        self.assertIn("sin comprobar", tabla[1]["resultado"])
        self.assertNotEqual(tabla[1]["resultado"], "OK")
        self.assertEqual(tabla[2]["resultado"], "OK")

    def test_excepcion_con_motivo_silencia(self):
        c = self.tmp / "exc1"
        shutil.copytree(self.malo, c)
        (c / ".revisor_excepciones").write_text(
            "# comentario\nFIREBASE_ABIERTO firestore.rules # reglas abiertas solo para el emulador local\n", encoding="utf-8")
        rev = rc.revisar(c, externas=False)
        self.assertFalse([h for h in rev.hallazgos if h.regla == "FIREBASE_ABIERTO"])
        self.assertEqual(len(rev.excepciones_aplicadas), 1)
        self.assertIn("emulador local", rev.excepciones_aplicadas[0].excepcion)
        self.assertEqual(rev.n_bloquea(), 6)
        self.assertIn("emulador local", Path(rev.informe).read_text(encoding="utf-8"))

    def test_excepcion_sin_motivo_se_ignora_y_avisa(self):
        c = self.tmp / "exc2"
        shutil.copytree(self.malo, c)
        (c / ".revisor_excepciones").write_text(
            "# uno\nSERVICE_ROLE_CLIENTE web/app.js\nSUPABASE_SIN_RLS supabase/**/*.sql # ok\n"
            "FIREBASE_ABIERTO firestore.rules #\n", encoding="utf-8")
        rev = rc.revisar(c, externas=False)
        reglas = {h.regla for h in rev.hallazgos if h.grado == "BLOQUEA"}
        self.assertIn("SERVICE_ROLE_CLIENTE", reglas)
        self.assertIn("SUPABASE_SIN_RLS", reglas)
        self.assertIn("FIREBASE_ABIERTO", reglas)
        avisos = [h for h in rev.hallazgos if h.regla == "EXCEPCION_SIN_MOTIVO"]
        self.assertEqual(sorted(h.linea for h in avisos), [2, 3, 4])
        self.assertTrue(all(h.grado == "AVISA" and "sin motivo en linea" in h.mensaje for h in avisos))
        self.assertEqual(rev.excepciones_aplicadas, [])

    def test_codigo_de_salida_y_consola(self):
        inf = self.tmp / "informe_malo.md"
        r, out = silencio(rc.main, [str(self.malo), "--sin-externas", "--informe", str(inf)])
        self.assertEqual(r, 1)
        self.assertIn("NO ENTREGAR", out)
        self.assertTrue(inf.exists())
        r2, out2 = silencio(rc.main, [str(self.limpio), "--sin-externas", "--informe", str(self.tmp / "informe_limpio.md")])
        self.assertEqual(r2, 0)
        self.assertIn("BLOQUEA 0", out2)
        r3, out3 = silencio(rc.main, [str(self.malo), "--sin-externas", "--json", "--informe", str(inf)])
        self.assertEqual(r3, 1)
        self.assertEqual(json.loads(out3)["bloquea"], 7)

    def test_informe_con_parte_m_cobertura_y_quien(self):
        inf = self.tmp / "informe_quien.md"
        silencio(rc.main, [str(self.limpio), "--sin-externas", "--informe", str(inf), "--quien", "nova"])
        md = inf.read_text(encoding="utf-8")
        self.assertIn("Parte [M]", md)
        self.assertIn("- [ ] (15)", md)
        self.assertIn("- [ ] (N1) La autorizacion no vive en el cliente Flet", md)
        self.assertIn("Si programo Nova, revisa Claude", md)
        self.assertIn("programo: nova; revisa: Claude", md)
        self.assertIn("Tabla de cobertura por nivel de pentest", md)
        for n in range(1, 11):
            self.assertRegex(md, rf"\| {n} \| ")
        self.assertIn("Herramientas", md)
        self.assertIn("NO corrio", md)

    def test_informe_va_a_2_versiones_pruebas_si_existe(self):
        c = self.tmp / "con_pruebas"
        shutil.copytree(self.limpio, c)
        (c / "2_versiones" / "pruebas").mkdir(parents=True)
        rev = rc.revisar(c, externas=False)
        self.assertEqual(Path(rev.informe).resolve(), (c / "2_versiones" / "pruebas" / "REVISION_CONSTRUCCION.md").resolve())

    def test_no_filtra_valores_de_secretos(self):
        inf = self.tmp / "informe_fuga.md"
        _, out = silencio(rc.main, [str(self.malo), "--sin-externas", "--informe", str(inf)])
        todo = out + inf.read_text(encoding="utf-8")
        _, out_json = silencio(rc.main, [str(self.malo), "--sin-externas", "--json", "--informe", str(inf)])
        todo += out_json
        for valor in (ej.FALSO[:26], ej.FALSO[:32], ej.FALSO[:12], "sk_test_" + ej.FALSO[:8]):
            self.assertNotIn(valor, todo)

    def test_gitignore_simple_protege_el_env(self):
        c = self.tmp / "gi"
        shutil.copytree(self.malo, c)
        (c / ".gitignore").write_text(".env\n", encoding="utf-8")
        rev = rc.revisar(c, externas=False)
        self.assertFalse([h for h in rev.hallazgos if h.regla == "ENV_SIN_IGNORAR"])

    def test_matriz_imprime_los_10_niveles(self):
        r, out = silencio(rc.main, ["--matriz"])
        self.assertEqual(r, 0)
        for n in range(0, 11):
            self.assertIn(f"### Nivel {n}:", out)
        for e in MN.ESTADOS:
            self.assertIn(e, out)

    def test_matriz_solo_usa_reglas_que_existen(self):
        self.assertFalse(MN.reglas_usadas() - set(rc.REGLAS))
        for n in range(1, 11):
            self.assertTrue(MN.MATRIZ[n])
            self.assertTrue(all(est in MN.ESTADOS for _, est, _, _ in MN.MATRIZ[n]))
        # los puntos SOLO_ATACANDO y REVISION no llevan regla; los CUBIERTO si
        for pts in MN.MATRIZ.values():
            for _, est, reglas, _ in pts:
                self.assertEqual(bool(reglas), est == MN.CUBIERTO)


class TestProyectoEmpezado(Base):
    def capas(self, rev):
        return [(h.grado, h.archivo, h.mensaje) for h in rev.hallazgos if h.regla == "CAPAS"]

    def test_deuda_es_aviso_y_lo_nuevo_se_marca(self):
        c = ej.generar_flet_empezado(self.carpeta("emp"))
        self.assertFalse((c / "ARQUITECTURA.md").exists())
        silencio(arquitectura.main, ["--existente", str(c)])
        rev0 = rc.revisar(c, externas=False)
        self.assertEqual(rev0.n_bloquea(), 0)
        capas0 = self.capas(rev0)
        self.assertEqual(len(capas0), 1)  # un solo AVISA con la lista de la deuda
        self.assertEqual(capas0[0][0], "AVISA")
        self.assertIn("deuda conocida: 2", capas0[0][2])
        self.assertNotIn("NUEVA", capas0[0][2])
        self.assertFalse([h for h in rev0.hallazgos if h.regla == "SIN_ARQUITECTURA"])
        base = {(h.regla, h.grado, h.archivo, h.mensaje) for h in rev0.hallazgos}

        # panel admin nuevo que sigue las capas: no genera avisos nuevos
        ej.anadir_panel_admin_correcto(c)
        rev1 = rc.revisar(c, externas=False)
        self.assertEqual(rev1.n_bloquea(), 0)
        self.assertEqual({(h.regla, h.grado, h.archivo, h.mensaje) for h in rev1.hallazgos}, base)

        # un archivo nuevo que rompe capas: violacion NUEVA (sigue siendo AVISA, nunca BLOQUEA)
        ej.anadir_archivo_que_rompe_capas(c)
        rev2 = rc.revisar(c, externas=False)
        self.assertEqual(rev2.n_bloquea(), 0)
        nuevas = [x for x in self.capas(rev2) if "NUEVA" in x[2]]
        self.assertEqual(len(nuevas), 1)
        self.assertEqual(nuevas[0][0], "AVISA")
        self.assertEqual(nuevas[0][1], "gestor/views/admin/atajo.py")
        self.assertIn("gestor.db.admin_repo", nuevas[0][2])

    def test_tabla_de_cobertura_del_empezado(self):
        c = ej.generar_flet_empezado(self.carpeta("emp_cob"))
        silencio(arquitectura.main, ["--existente", str(c)])
        tabla = {f["nivel"]: f for f in rc.revisar(c, externas=False).cobertura()}
        self.assertIn("1 hallazgos", tabla[6]["resultado"])  # la deuda de capas (nivel 6)
        self.assertEqual(tabla[10]["resultado"], "-")


# ======================================================================================= reservas_mini_like
class TestReservasMiniLike(Base):
    """API stdlib + Flet con carpetas api/ y ui_flet/ (presentacion), servicios/, datos/ y config.py."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.c = ej.generar_reservas_mini_like(cls.tmp / "rm")
        cls.info = arquitectura.diagnosticar(cls.c.resolve())
        silencio(arquitectura.main, ["--existente", str(cls.c)])
        cls.md = (cls.c / "ARQUITECTURA.md").read_text(encoding="utf-8")
        cls.rev = rc.revisar(cls.c, externas=False)

    def hs(self, regla, archivo=None):
        return [h for h in self.rev.hallazgos if h.regla == regla and (archivo is None or h.archivo == archivo)]

    def test_capas_api_y_ui_flet_son_presentacion_hermanas(self):
        self.assertEqual(self.info["presentes"], ["ui", "servicios", "datos", "config"])
        self.assertNotIn("(sin capa)", self.info["capas"])
        self.assertEqual(arquitectura.prefijos_capa(self.info, "ui"), ["api", "ui_flet"])
        cfg = leer_ini(self.c / ".importlinter")  # configparser lo lee
        capas = cfg["importlinter:contract:capas"]["layers"].split("\n")
        self.assertEqual([x.strip() for x in capas if x.strip()], ["api | ui_flet", "servicios", "datos", "config"])
        self.assertIn("config", cfg["importlinter"]["root_packages"].split())  # config.py suelto tambien es raiz

    def test_deuda_la_presentacion_salta_servicios(self):
        saltos = {(s, t) for s, t, _, _ in self.info["saltos"]}
        self.assertEqual(saltos, {("ui_flet.app", "datos.repositorio"), ("api.servidor", "datos.repositorio")})
        self.assertIn("`ui_flet.app` -> `datos.repositorio`", self.md)
        self.assertIn("`api.servidor` -> `datos.repositorio`", self.md)
        capas = self.hs("CAPAS")
        self.assertEqual(len(capas), 1)  # un solo AVISA con la lista de deuda (comprobador propio, sin lint-imports)
        self.assertIn("deuda conocida: 2", capas[0].mensaje)
        self.assertNotIn("NUEVA", capas[0].mensaje)

    def test_hermanas_no_se_importan_y_lo_nuevo_se_marca(self):
        c = self.tmp / "rm_hermanas"
        shutil.copytree(self.c, c)
        (c / "api" / "extra.py").write_text("from ui_flet import app\n", encoding="utf-8")
        rev = rc.revisar(c, externas=False)
        nuevas = [h for h in rev.hallazgos if h.regla == "CAPAS" and "NUEVA" in h.mensaje]
        self.assertEqual([h.archivo for h in nuevas], ["api/extra.py"])
        self.assertIn("ui_flet.app", nuevas[0].mensaje)

    def test_recomendacion_con_nombres_reales(self):
        self.assertIn("`ui_flet/admin/` + `servicios/admin...`", self.md)
        self.assertNotIn("`ui/admin/`", self.md)
        self.assertNotIn("carpetas sin capa", self.md)  # no hay ninguna carpeta sin capa

    def test_secreto_de_expresion_es_nota_y_el_literal_bloquea(self):
        ln = {i: t for i, t in enumerate((self.c / "api" / "servidor.py").read_text(encoding="utf-8").splitlines(), 1)}
        sec = {h.linea: h for h in self.hs("SECRETO", "api/servidor.py")}
        l1 = next(i for i, t in ln.items() if 'token = self.headers.get("Authorization", "").removeprefix("Bearer ")' in t)
        l2 = next(i for i, t in ln.items() if "token = f\"{usuario['id']}-{config.SECRET_KEY[:6]}\"" in t)
        for n in (l1, l2):
            # 15/12: desde el escaner "solo literales" (14/12) una expresion ya ni se marca; si sale, solo NOTA
            # (como mucho NOTA o el AVISA generico de entropia alta, que no bloquea: lo que importa es que NO bloquee)
            if n in sec:
                self.assertIn(sec[n].grado, ("NOTA", "AVISA"))
        self.assertEqual([(h.regla, h.archivo) for h in self.rev.hallazgos if h.grado == "BLOQUEA"], [("SECRETO", "config.py")])

    def test_secreto_literal_en_python_y_en_js(self):
        c = self.carpeta("literales")
        w = lambda rel, t: ((c / rel).parent.mkdir(parents=True, exist_ok=True), (c / rel).write_text(t, encoding="utf-8"))
        v = ej.FALSO[:40]
        w("a.py", f'api_token = "{v}"\nheaders = {{"token": "{v}"}}\nllamar(secret="{v}")\n'
                  'otro_token = leer("entrada-de-usuario-larga-1234")\ntoken = f"{usuario}-{config.SECRET_KEY[:6]}"\n')
        w("b.js", f'const API_TOKEN = "{v}";\nconst auth = headers.get("Authorization-Cabecera-Larga-1").slice(7);\n')
        rev = rc.revisar(c, externas=False)
        grado = {(h.archivo, h.linea): h.grado for h in rev.hallazgos if h.regla == "SECRETO"}
        self.assertEqual(grado[("a.py", 1)], "BLOQUEA")
        self.assertEqual(grado[("a.py", 2)], "BLOQUEA")
        self.assertEqual(grado[("a.py", 3)], "BLOQUEA")
        self.assertNotEqual(grado.get(("a.py", 4)), "BLOQUEA")
        self.assertNotEqual(grado.get(("a.py", 5)), "BLOQUEA")
        self.assertEqual(grado[("b.js", 1)], "BLOQUEA")
        self.assertNotEqual(grado.get(("b.js", 2)), "BLOQUEA")

    def test_reglas_nuevas_con_su_grado(self):
        esperadas = {"HASH_DEBIL": "AVISA", "TRAZA_AL_CLIENTE": "AVISA", "CORS_ABIERTO": "AVISA",
                     "ESCUCHA_TODAS": "NOTA", "LOGIN_SIN_LIMITE": "AVISA"}
        for regla, grado in esperadas.items():
            hs = self.hs(regla)
            self.assertEqual(len(hs), 1, (regla, [(h.archivo, h.linea) for h in hs]))
            self.assertEqual(hs[0].grado, grado)
        self.assertEqual(self.hs("TRAZA_AL_CLIENTE")[0].archivo, "api/servidor.py")
        self.assertEqual(self.hs("CORS_ABIERTO")[0].archivo, "api/servidor.py")
        self.assertEqual(self.hs("ESCUCHA_TODAS")[0].archivo, "api/servidor.py")
        self.assertEqual(self.hs("LOGIN_SIN_LIMITE")[0].archivo, "api/servidor.py")

    def test_md5_de_checksum_no_salta_pero_el_de_contrasena_si(self):
        h = self.hs("HASH_DEBIL")[0]
        self.assertEqual(h.archivo, "datos/repositorio.py")
        texto = (self.c / h.archivo).read_text(encoding="utf-8").splitlines()[h.linea - 1]
        self.assertIn("password.encode()", texto)
        self.assertNotIn("f.read()", texto)

    def test_hash_con_kdf_y_login_con_limite_no_avisan(self):
        c = self.tmp / "rm_ok"
        shutil.copytree(self.c, c)
        (c / "datos" / "repositorio.py").write_text(
            "import hashlib\n\n\ndef hash_password(password, sal):\n"
            "    return hashlib.pbkdf2_hmac('sha256', password.encode(), sal, 600000)\n\n\n"
            "def antiguo(password):  # md5 con KDF en la misma funcion: no se avisa\n"
            "    import bcrypt\n    return hashlib.md5(password.encode()).hexdigest(), bcrypt\n\n\n"
            "def listar_pistas():\n    return []\n\n\ndef usuario_por_email(e):\n    return None\n\n\ndef crear_tablas():\n    pass\n",
            encoding="utf-8")
        (c / "servicios" / "limite.py").write_text("MAX_INTENTOS = 5  # bloqueo tras 5 intentos fallidos\n", encoding="utf-8")
        rev = rc.revisar(c, externas=False)
        reglas = {h.regla for h in rev.hallazgos}
        self.assertNotIn("HASH_DEBIL", reglas)
        self.assertNotIn("LOGIN_SIN_LIMITE", reglas)

    def test_traza_prudente(self):
        c = self.carpeta("trazas")
        (c / "m.py").write_text(
            "import logging\nimport traceback\n\n\n"
            "def util(x):\n    try:\n        return int(x)\n    except ValueError as e:\n        return str(e)\n\n\n"
            "def log_solo(x):\n    try:\n        return int(x)\n    except ValueError:\n        logging.error(traceback.format_exc())\n\n\n"
            "def vista(request):\n    try:\n        return 1\n    except Exception as e:\n        detalle = repr(e)\n"
            "        return JSONResponse({'detalle': detalle}, status_code=500)\n", encoding="utf-8")
        rev = rc.revisar(c, externas=False)
        lineas = [h.linea for h in rev.hallazgos if h.regla == "TRAZA_AL_CLIENTE"]
        self.assertEqual(lineas, [24])  # solo la vista; ni el helper que devuelve str(e) ni el log

    def test_cors_y_escucha_variantes(self):
        c = self.carpeta("cors")
        (c / "a.py").write_text(
            "app.add_middleware(CORSMiddleware, allow_origins=['*'])\nCORS(app)\nCORS(app, origins=['https://x.test'])\n"
            "ft.app(target=main, host='0.0.0.0')\nHOST = '127.0.0.1'\n", encoding="utf-8")
        rev = rc.revisar(c, externas=False)
        self.assertEqual(sorted(h.linea for h in rev.hallazgos if h.regla == "CORS_ABIERTO"), [1, 2])
        self.assertEqual([h.linea for h in rev.hallazgos if h.regla == "ESCUCHA_TODAS"], [4])

    def test_ids_en_informe_y_tabla_de_cobertura(self):
        md = Path(self.rev.informe).read_text(encoding="utf-8")
        for regla in ("HASH_DEBIL", "TRAZA_AL_CLIENTE", "CORS_ABIERTO", "ESCUCHA_TODAS", "LOGIN_SIN_LIMITE"):
            self.assertIn(f"-> {regla} ->", md)  # detalle de la tabla de cobertura
            self.assertIn(f"`{regla}` ", md)  # listado de hallazgos
            self.assertIn(regla, MN.reglas_usadas())
            self.assertIn(regla, rc.REGLAS)
        tabla = {f["nivel"]: f for f in self.rev.cobertura()}
        self.assertIn("hallazgos", tabla[8]["resultado"])  # ESCUCHA_TODAS (NOTA) cuenta en la tabla


# ======================================================================================= reglas de endurecimiento
REGLAS_ENDURECIMIENTO = ("DESERIALIZACION_INSEGURA", "XFF_SIN_PROXY", "RUTA_SENSIBLE_SIN_LIMITE", "CACHE_PRIVADA",
                         "CORS_CREDENCIALES", "IDOR_SIN_PROPIETARIO", "LISTADO_SIN_LIMITE", "HTTP_SIN_TIMEOUT",
                         "SUBIDA_SIN_LIMITE", "COOKIE_SIN_FLAGS", "SECRETO_DEBIL", "REGEX_SIN_TOPE", "CUERPO_SIN_LIMITE", "DOCS_EXPUESTOS",
                         "XFF_COMODIN")
REGLAS_SEMGREP_PROPIAS = ("SEMGREP_SSRF", "SEMGREP_RUTA_ARCHIVO", "SEMGREP_JWT_SIN_FIRMA")

CAB_FASTAPI = ("from fastapi import Depends, FastAPI, Query, Request, Response, UploadFile\n"
               "from api.base import Item, get_current_user, session\n\napp = FastAPI()\n\n\n")


class TestEndurecimiento(Base):
    """Una pareja (salta / limpio) por cada regla nueva, mas expresiones normales que NO deben dar falso positivo."""

    def revisar(self, nombre: str, archivos: dict, extra_excepciones: str | None = None):
        c = self.carpeta(nombre)
        for rel, txt in archivos.items():
            p = c / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(txt, encoding="utf-8")
        if extra_excepciones:
            (c / ".revisor_excepciones").write_text(extra_excepciones, encoding="utf-8")
        return rc.revisar(c, externas=False)

    def hs(self, rev, regla):
        return [h for h in rev.hallazgos if h.regla == regla]

    def salta(self, regla, codigo, nombre=None, archivo="api/main.py", grado=None, **extra):
        rev = self.revisar(nombre or f"s_{regla}", {archivo: codigo, **extra})
        hs = self.hs(rev, regla)
        self.assertTrue(hs, f"{regla} deberia saltar con:\n{codigo}")
        if grado:
            self.assertTrue(all(h.grado == grado for h in hs), [(h.linea, h.grado) for h in hs])
        return rev

    def limpio(self, regla, codigo, nombre=None, archivo="api/main.py", **extra):
        rev = self.revisar(nombre or f"l_{regla}", {archivo: codigo, **extra})
        self.assertFalse(self.hs(rev, regla), f"{regla} NO deberia saltar con:\n{codigo}\n{[(h.linea, h.mensaje) for h in self.hs(rev, regla)]}")
        return rev

    # ---- identificadores
    def test_ids_en_reglas_y_en_matriz(self):
        usadas = MN.reglas_usadas()
        for r in REGLAS_ENDURECIMIENTO + REGLAS_SEMGREP_PROPIAS:
            self.assertIn(r, rc.REGLAS, r)
            self.assertIn(r, usadas, r)

    # ---- 1 DESERIALIZACION_INSEGURA
    def test_deserializacion(self):
        self.salta("DESERIALIZACION_INSEGURA", "import pickle\n\n\ndef cargar(f):\n    return pickle.load(f)\n", "des1")
        self.salta("DESERIALIZACION_INSEGURA", "import yaml\n\n\ndef cargar(f):\n    return yaml.load(f)\n", "des2")
        self.salta("DESERIALIZACION_INSEGURA", CAB_FASTAPI + "@app.post('/c')\nasync def c(request: Request):\n    d = await request.json()\n    return eval(d['x'])\n",
                   "des3", grado="BLOQUEA")

    def test_deserializacion_limpio(self):
        self.limpio("DESERIALIZACION_INSEGURA", "import yaml\n\n\ndef cargar(f):\n    return yaml.safe_load(f)\n", "desl1")
        self.limpio("DESERIALIZACION_INSEGURA", "import yaml\n\n\ndef cargar(f):\n    return yaml.load(f, Loader=yaml.SafeLoader)\n", "desl2")
        self.limpio("DESERIALIZACION_INSEGURA", "import json\n\n\ndef cargar(f):\n    return json.load(f)\n", "desl3")

    # ---- 2 XFF_SIN_PROXY
    def test_xff(self):
        self.salta("XFF_SIN_PROXY", CAB_FASTAPI + "def ip(request: Request):\n    return request.headers.get('x-forwarded-for')\n", "xff1")

    def test_xff_limpio(self):
        self.limpio("XFF_SIN_PROXY", CAB_FASTAPI + "def ip(request: Request):\n    return request.client.host\n", "xffl1")
        self.limpio("XFF_SIN_PROXY",
                    "from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware\n" + CAB_FASTAPI +
                    "app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=['10.0.0.5'])\n\n\n"
                    "def ip(request: Request):\n    return request.headers.get('x-forwarded-for')\n", "xffl2")

    # ---- 3 RUTA_SENSIBLE_SIN_LIMITE
    def test_ruta_sensible(self):
        self.salta("RUTA_SENSIBLE_SIN_LIMITE", CAB_FASTAPI + "@app.post('/login')\nasync def login(request: Request):\n    return {}\n", "rs1")

    def test_ruta_sensible_limpio(self):
        self.limpio("RUTA_SENSIBLE_SIN_LIMITE",
                    CAB_FASTAPI + "@app.post('/login')\n@limiter.limit('5/minute')\nasync def login(request: Request):\n    return {}\n", "rsl1")
        self.limpio("RUTA_SENSIBLE_SIN_LIMITE", CAB_FASTAPI + "@app.get('/salud')\ndef salud():\n    return {}\n", "rsl2")  # ruta no sensible

    # ---- 4 CACHE_PRIVADA
    def test_cache_privada(self):
        self.salta("CACHE_PRIVADA", CAB_FASTAPI + "@app.get('/perfil')\ndef perfil(response: Response, user=Depends(get_current_user)):\n"
                   "    response.headers['Cache-Control'] = 'public, max-age=3600'\n    return {'u': user}\n", "cp1")

    def test_cache_privada_limpio(self):
        self.limpio("CACHE_PRIVADA", CAB_FASTAPI + "@app.get('/perfil')\ndef perfil(response: Response, user=Depends(get_current_user)):\n"
                    "    response.headers['Cache-Control'] = 'private, no-store'\n    return {'u': user}\n", "cpl1")

    # ---- 5 CORS_CREDENCIALES (BLOQUEA)
    def test_cors_credenciales(self):
        self.salta("CORS_CREDENCIALES", "from fastapi import FastAPI\nfrom fastapi.middleware.cors import CORSMiddleware\napp = FastAPI()\n"
                   "app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_credentials=True)\n", "cors1", grado="BLOQUEA")
        self.salta("CORS_CREDENCIALES", "const cors = require('cors');\napp.use(cors({ origin: '*', credentials: true }));\n", "cors2",
                   archivo="web/server.js", grado="BLOQUEA")

    def test_cors_credenciales_limpio(self):
        self.limpio("CORS_CREDENCIALES", "from fastapi import FastAPI\nfrom fastapi.middleware.cors import CORSMiddleware\napp = FastAPI()\n"
                    "app.add_middleware(CORSMiddleware, allow_origins=['https://app.ejemplo.test'], allow_credentials=True)\n", "corsl1")
        self.limpio("CORS_CREDENCIALES", "const cors = require('cors');\napp.use(cors({ origin: ['https://app.ejemplo.test'], credentials: true }));\n",
                    "corsl2", archivo="web/server.js")

    # ---- 6 IDOR_SIN_PROPIETARIO (heuristico)
    def test_idor(self):
        self.salta("IDOR_SIN_PROPIETARIO", CAB_FASTAPI + "@app.get('/items/{item_id}')\ndef leer(item_id: int, user=Depends(get_current_user)):\n"
                   "    return session.get(Item, item_id)\n", "idor1")

    def test_idor_limpio(self):
        self.limpio("IDOR_SIN_PROPIETARIO", CAB_FASTAPI + "@app.get('/items/{item_id}')\ndef leer(item_id: int, user=Depends(get_current_user)):\n"
                    "    item = session.get(Item, item_id)\n    if item is None or item.owner_id != user.id:\n        raise PermissionError()\n"
                    "    return item\n", "idorl1")

    # ---- 7 LISTADO_SIN_LIMITE
    def test_listado(self):
        self.salta("LISTADO_SIN_LIMITE", CAB_FASTAPI + "@app.get('/items')\ndef listar(limit: int = Query(100), user=Depends(get_current_user)):\n"
                   "    return session.query(Item).all()\n", "lis1")

    def test_listado_limpio(self):
        self.limpio("LISTADO_SIN_LIMITE", CAB_FASTAPI + "@app.get('/items')\ndef listar(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),"
                    " user=Depends(get_current_user)):\n    return session.query(Item).limit(limit).offset(offset).all()\n", "lisl1")

    # ---- 8 HTTP_SIN_TIMEOUT
    def test_http_sin_timeout(self):
        self.salta("HTTP_SIN_TIMEOUT", "import requests\n\n\ndef f():\n    return requests.get('https://api.ejemplo.test/x').json()\n", "to1")

    def test_http_con_timeout_limpio(self):
        self.limpio("HTTP_SIN_TIMEOUT", "import requests\n\n\ndef f():\n    return requests.get('https://api.ejemplo.test/x', timeout=5).json()\n", "tol1")

    # ---- 9 SUBIDA_SIN_LIMITE
    def test_subida(self):
        self.salta("SUBIDA_SIN_LIMITE", CAB_FASTAPI + "@app.post('/subir')\nasync def subir(archivo: UploadFile):\n"
                   "    return await archivo.read()\n", "sub1")
        self.salta("SUBIDA_SIN_LIMITE", "from flask import Flask, request\napp = Flask(__name__)\n\n\n@app.route('/a', methods=['POST'])\n"
                   "def a():\n    f = request.files['x']\n    f.save('static/' + f.filename)\n    return 'ok'\n", "sub2", archivo="api/web.py")

    def test_subida_limpio(self):
        self.limpio("SUBIDA_SIN_LIMITE", CAB_FASTAPI + "MAX_SUBIDA = 5 * 1024 * 1024\n\n\n@app.post('/subir')\nasync def subir(archivo: UploadFile):\n"
                    "    c = await archivo.read()\n    if len(c) > MAX_SUBIDA:\n        raise ValueError('grande')\n    return len(c)\n", "subl1")

    # ---- 10 COOKIE_SIN_FLAGS
    def test_cookie(self):
        self.salta("COOKIE_SIN_FLAGS", CAB_FASTAPI + "def f(response: Response):\n    response.set_cookie('sid', 'x')\n", "ck1")
        self.salta("COOKIE_SIN_FLAGS", "from flask import Flask\napp = Flask(__name__)\napp.config['SESSION_COOKIE_SECURE'] = False\n", "ck2", archivo="api/web.py")

    def test_cookie_limpio(self):
        self.limpio("COOKIE_SIN_FLAGS", CAB_FASTAPI + "def f(response: Response):\n    response.set_cookie('sid', 'x', httponly=True, secure=True, samesite='lax')\n", "ckl1")
        self.limpio("COOKIE_SIN_FLAGS", "const express = require('express');\nconst app = express();\n"
                    "app.get('/a', (req, res) => { res.cookie('sid', 'x', { httpOnly: true, secure: true, sameSite: 'lax' }); });\n", "ckl2", archivo="web/server.js")

    # ---- 11 SECRETO_DEBIL (BLOQUEA)
    def test_secreto_debil(self):
        self.salta("SECRETO_DEBIL", "SECRET_KEY = 'changeme'\n", "sd1", archivo="api/ajustes.py", grado="BLOQUEA")
        self.salta("SECRETO_DEBIL", "const JWT_SECRET = 'changeme';\n", "sd2", archivo="web/server.js", grado="BLOQUEA")
        self.salta("SECRETO_DEBIL", "from flask import Flask\napp = Flask(__name__)\napp.secret_key = 'dev'\n", "sd3", archivo="api/web.py", grado="BLOQUEA")

    def test_secreto_debil_limpio(self):
        self.limpio("SECRETO_DEBIL", "import os\nSECRET_KEY = os.environ['SECRET_KEY']\n", "sdl1", archivo="api/ajustes.py")
        self.limpio("SECRETO_DEBIL", "import os\nSECRET_KEY = os.getenv('SECRET_KEY')\n", "sdl2", archivo="api/ajustes.py")
        self.limpio("SECRETO_DEBIL", "const JWT_SECRET = process.env.JWT_SECRET;\n", "sdl3", archivo="web/server.js")

    # ---- 12 REGEX_SIN_TOPE
    ENTRADA = ("import re\nfrom fastapi import FastAPI, Query, Request\nfrom pydantic import BaseModel, Field\n\napp = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)\n\n\n"
               "class Entrada(BaseModel):\n    texto: str\n    codigo: str = Field(max_length=3)\n\n\n")

    def test_regex_patron_peligroso(self):
        self.salta("REGEX_SIN_TOPE", "import re\n\nX = re.compile(r'(a+)+$')\n", "re1")
        self.salta("REGEX_SIN_TOPE", "import re\n\nX = re.compile(r'(\\w*)*;')\n", "re2")
        self.salta("REGEX_SIN_TOPE", "import re\n\nEMAIL = re.compile(r'[a-z0-9._%+-]+@[a-z0-9.-]+$')\n", "re3")
        self.salta("REGEX_SIN_TOPE", "import re\n\nX = re.compile(r'clave\\s*[:\\-]?\\s*(\\w+)')\n", "re4")

    def test_regex_texto_de_la_peticion_sin_tope(self):
        self.salta("REGEX_SIN_TOPE", self.ENTRADA + "@app.post('/a')\ndef a(body: Entrada):\n    return re.search(r'hola', body.texto)\n", "re5")
        self.salta("REGEX_SIN_TOPE", self.ENTRADA + "@app.post('/b')\nasync def b(request: Request):\n    d = await request.json()\n"
                   "    return re.findall(r'\\d+', d['x'])\n", "re6")
        # la funcion auxiliar alcanzada desde la ruta
        rev = self.salta("REGEX_SIN_TOPE", self.ENTRADA + "def _limpiar(t):\n    return re.sub(r'\\s+', ' ', t)\n\n\n"
                         "@app.post('/c')\ndef c(body: Entrada):\n    return _limpiar(body.texto)\n", "re7")
        self.assertEqual(len(self.hs(rev, "REGEX_SIN_TOPE")), 1)
        # regex compilada
        self.salta("REGEX_SIN_TOPE", self.ENTRADA + "PAT = re.compile(r'^[a-z]+')\n\n\n@app.post('/d')\ndef d(body: Entrada):\n    return PAT.match(body.texto)\n", "re8")

    def test_regex_normal_no_salta(self):
        self.limpio("REGEX_SIN_TOPE", "import re\n\nFECHA = re.compile(r'^\\d{4}-\\d{2}-\\d{2}$')\n", "rel1")
        self.limpio("REGEX_SIN_TOPE", self.ENTRADA + "@app.get('/n')\ndef n(texto: str):\n    if len(texto) > 200:\n        raise ValueError('largo')\n"
                    "    return re.sub(r'\\s+', ' ', texto)\n", "rel2")
        self.limpio("REGEX_SIN_TOPE", self.ENTRADA + "@app.post('/m')\ndef m(body: Entrada):\n    return re.match(r'[A-Z]{3}', body.codigo)\n", "rel3")
        self.limpio("REGEX_SIN_TOPE", self.ENTRADA + "NOMBRES = ['a', 'b']\n\n\n@app.get('/k')\ndef k():\n    return [x for x in NOMBRES if re.match(r'^\\w+$', x)]\n", "rel4")
        self.limpio("REGEX_SIN_TOPE", self.ENTRADA + "@app.get('/q')\ndef q(texto: str = Query(max_length=50)):\n    return re.sub(r'\\s+', ' ', texto)\n", "rel5")
        self.limpio("REGEX_SIN_TOPE", self.ENTRADA + "@app.get('/t')\ndef t(texto: str):\n    return re.sub(r'\\s+', ' ', texto[:200])\n", "rel6")
        self.limpio("REGEX_SIN_TOPE", "import re\n\nOK = re.compile(r'^[A-Za-z0-9_]+$')\nOTRO = re.compile(r'^\\s+|\\s+$')\n", "rel7")

    # ---- 13 CUERPO_SIN_LIMITE
    def test_cuerpo_sin_limite(self):
        rev = self.salta("CUERPO_SIN_LIMITE", "from fastapi import FastAPI\n\napp = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)\n", "cu1")
        self.assertEqual([(h.archivo, h.linea) for h in self.hs(rev, "CUERPO_SIN_LIMITE")], [("api/main.py", 3)])
        self.salta("CUERPO_SIN_LIMITE", "from flask import Flask\n\napp = Flask(__name__)\n", "cu2")
        # una sola vez por proyecto aunque haya varias apps
        rev = self.revisar("cu3", {"api/a.py": "from fastapi import FastAPI\napp = FastAPI()\n", "api/b.py": "from fastapi import FastAPI\napp = FastAPI()\n"})
        self.assertEqual(len(self.hs(rev, "CUERPO_SIN_LIMITE")), 1)

    def test_cuerpo_con_limite_no_salta(self):
        base = "from fastapi import FastAPI, Request\n\napp = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)\n\n\n"
        self.limpio("CUERPO_SIN_LIMITE", base + "@app.middleware('http')\nasync def tope(request: Request, call_next):\n"
                    "    if int(request.headers.get('Content-Length', 0)) > 1_000_000:\n        raise ValueError('grande')\n    return await call_next(request)\n", "cul1")
        self.limpio("CUERPO_SIN_LIMITE", base + "MAX_BODY = 1_000_000\n", "cul2")
        self.limpio("CUERPO_SIN_LIMITE", base + "@app.post('/x')\nasync def x(request: Request):\n    if len(await request.body()) > 5000:\n        raise ValueError('grande')\n", "cul3")
        self.limpio("CUERPO_SIN_LIMITE", "from flask import Flask\n\napp = Flask(__name__)\napp.config['MAX_CONTENT_LENGTH'] = 1024 * 1024\n", "cul4")
        self.limpio("CUERPO_SIN_LIMITE", "def hola():\n    return 1\n", "cul5")  # sin framework web no hay nada que limitar

    # ---- 14 DOCS_EXPUESTOS
    def test_docs_expuestos(self):
        self.salta("DOCS_EXPUESTOS", "from fastapi import FastAPI\n\napp = FastAPI()\n", "dx1", grado="AVISA")
        self.salta("DOCS_EXPUESTOS", "from fastapi import FastAPI\n\napp = FastAPI(docs_url=None, redoc_url=None)\n", "dx2")  # falta openapi_url
        self.salta("DOCS_EXPUESTOS", "from fastapi import FastAPI\n\napp = FastAPI(docs_url='/docs', redoc_url=None, openapi_url=None)\n", "dx3")
        rev = self.salta("DOCS_EXPUESTOS", "import flet_fastapi\nfrom fastapi import FastAPI\n\napp = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)\n"
                         "sub = flet_fastapi.app(principal)\napp.mount('/panel', sub)\n", "dx4")
        self.assertIn("/panel/docs", self.hs(rev, "DOCS_EXPUESTOS")[0].mensaje)
        self.salta("DOCS_EXPUESTOS", "import flet as ft\nfrom fastapi import FastAPI\n\napp = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)\n"
                   "app.mount('/m', ft.app(target=main, export_asgi_app=True))\n", "dx5")

    def test_docs_desactivados_no_salta(self):
        self.limpio("DOCS_EXPUESTOS", "from fastapi import FastAPI\n\napp = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)\n", "dxl1")
        self.limpio("DOCS_EXPUESTOS", "import os\nfrom fastapi import FastAPI\n\nPROD = os.getenv('ENTORNO') == 'prod'\n"
                    "app = FastAPI(docs_url=None if PROD else '/docs', redoc_url=None if PROD else '/redoc', openapi_url=None if PROD else '/openapi.json')\n", "dxl2")
        self.limpio("DOCS_EXPUESTOS", "from fastapi import FastAPI\nfrom api.ajustes import DOCS_URL, REDOC_URL, OPENAPI_URL\n\n"
                    "app = FastAPI(docs_url=DOCS_URL, redoc_url=REDOC_URL, openapi_url=OPENAPI_URL)\n", "dxl3")
        # middleware que responde 404 a /docs, /redoc y /openapi.json
        self.limpio("DOCS_EXPUESTOS", "from fastapi import FastAPI, Request, Response\n\napp = FastAPI()\n\n\n@app.middleware('http')\n"
                    "async def sin_docs(request: Request, call_next):\n    if request.url.path.endswith(('/docs', '/redoc', '/openapi.json')):\n"
                    "        return Response(status_code=404)\n    return await call_next(request)\n"
                    "\n\ndef _rutas():\n    return ['/docs', '/openapi.json']\n", "dxl4")
        self.limpio("DOCS_EXPUESTOS", "import flet_fastapi\nfrom fastapi import FastAPI, Request, Response\n\napp = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)\n"
                    "app.mount('/panel', flet_fastapi.app(principal))\nRUTAS = ('/docs', '/openapi.json')\n\n\n@app.middleware('http')\n"
                    "async def sin_docs(request: Request, call_next):\n    if request.url.path.endswith(RUTAS):\n        return Response(status_code=404)\n"
                    "    return await call_next(request)\n", "dxl5")

    # ---- 15 XFF_COMODIN (BLOQUEA)
    def test_xff_comodin(self):
        casos = {
            "Dockerfile": 'CMD ["uvicorn", "api.main:app", "--forwarded-allow-ips", "*"]\n',
            "Dockerfile.prod": "CMD uvicorn api.main:app --forwarded-allow-ips=*\n",
            "docker-compose.yml": "services:\n  api:\n    command: uvicorn api.main:app --forwarded-allow-ips='*'\n",
            "docker-compose.override.yml": "services:\n  api:\n    environment:\n      - FORWARDED_ALLOW_IPS=*\n",
            "compose.yaml": "services:\n  api:\n    environment:\n      FORWARDED_ALLOW_IPS: \"*\"\n",
            "Procfile": "web: uvicorn api.main:app --forwarded-allow-ips \"*\"\n",
            "api.service": "[Service]\nExecStart=/usr/bin/uvicorn api.main:app --forwarded-allow-ips='*'\n",
            "arrancar.sh": "#!/bin/sh\nexec uvicorn api.main:app --forwarded-allow-ips=\"*\"\n",
            "arrancar.ps1": "uvicorn api.main:app --forwarded-allow-ips '*'\n",
            "gunicorn.conf.py": "forwarded_allow_ips = '*'\n",
            "run.py": "import uvicorn\nuvicorn.run('api.main:app', forwarded_allow_ips=\"*\")\n",
            "ajustes.toml": "forwarded_allow_ips = \"*\"\n",
            "servidor.ini": "[server]\nforwarded_allow_ips = *\n",
            ".env.example": "FORWARDED_ALLOW_IPS=*\n",
        }
        for i, (nombre, texto) in enumerate(casos.items()):
            rev = self.revisar(f"xc{i}", {nombre: texto})
            hs = self.hs(rev, "XFF_COMODIN")
            self.assertTrue(hs, f"XFF_COMODIN deberia saltar en {nombre}")
            self.assertTrue(all(h.grado == "BLOQUEA" for h in hs))
            self.assertGreaterEqual(rev.n_bloquea(), 1)

    def test_xff_comodin_con_ips_concretas_no_salta(self):
        casos = {
            "Dockerfile": 'CMD ["uvicorn", "api.main:app", "--forwarded-allow-ips", "127.0.0.1"]\n',
            "docker-compose.yml": "services:\n  api:\n    command: uvicorn api.main:app --forwarded-allow-ips=172.18.0.2\n",
            "Procfile": "web: uvicorn api.main:app --forwarded-allow-ips='10.0.0.0/8'\n",
            "run.py": "import uvicorn\nuvicorn.run('api.main:app', forwarded_allow_ips='10.0.0.5')\n",
            "arrancar.sh": "# antes: --forwarded-allow-ips=*\nexec uvicorn api.main:app --forwarded-allow-ips=127.0.0.1\n",
            ".env.example": "FORWARDED_ALLOW_IPS=127.0.0.1\n",
        }
        for i, (nombre, texto) in enumerate(casos.items()):
            rev = self.revisar(f"xcl{i}", {nombre: texto})
            self.assertFalse(self.hs(rev, "XFF_COMODIN"), f"XFF_COMODIN NO deberia saltar en {nombre}")

    # ---- falso positivo: URL de BD con contrasena de relleno (escaner de entropia, visto desde el revisor)
    def test_url_bd_marcador_no_bloquea_ni_en_tests_ni_en_md_pero_la_real_si(self):
        ar = "@"
        marcadores = ["pass", "password", "contrasena", "CONTRASENA", "xxx", "xxxx", "changeme", "<password>", "${DB_PASS}", "{password}",
                      "%(password)s"]
        archivos = {f"cfg/m{i}.yml": f"DB: mysql://cerca:{m}" + ar + "db:3306/cerca\n" for i, m in enumerate(marcadores)}
        archivos["tests/test_db.py"] = "URL = 'postgres://u:pass" + ar + "host/db'\n"
        archivos["docs/LEEME.md"] = "Usa `postgres://USUARIO:CONTRASENA" + ar + "host/db` como plantilla.\n"
        archivos["tests/guia.md"] = "mysql://cerca:changeme" + ar + "db:3306/cerca\n"
        rev = self.revisar("ub1", archivos)
        self.assertEqual([(h.archivo, h.linea) for h in rev.hallazgos if h.regla == "SECRETO" and h.grado == "BLOQUEA"], [])
        reales = {
            "cfg/real.yml": "DB: mysql://cerca:" + "Xk9#pQ2vLm" + ar + "db:3306/cerca\n",
            "tests/test_real.py": "URL = 'postgres://u:" + "s3cr3tP4ss" + ar + "host/db'\n",
            "docs/real.md": "postgres://u:" + "s3cr3tP4ss" + ar + "host/db\n",
        }
        rev = self.revisar("ub2", reales)
        bloq = {h.archivo for h in rev.hallazgos if h.regla == "SECRETO" and h.grado == "BLOQUEA"}
        self.assertEqual(bloq, set(reales))

    # ---- falso positivo: SUPABASE_SIN_RLS solo en proyectos con Supabase
    MARIADB = "CREATE TABLE reservas (id INT PRIMARY KEY AUTO_INCREMENT, nombre VARCHAR(80)) ENGINE=InnoDB;\n"

    def test_rls_no_salta_sin_supabase(self):
        self.limpio("SUPABASE_SIN_RLS", self.MARIADB, "rls1", archivo="db/esquema.sql")
        self.limpio("SUPABASE_SIN_RLS", "CREATE TABLE a (id INTEGER PRIMARY KEY);\n", "rls2", archivo="db/esquema.sql")
        rev = self.revisar("rls3", {"db/esquema.sql": self.MARIADB, "requirements.txt": "fastapi==0.115.0\nmysql-connector-python==9.0.0\n"})
        self.assertFalse(self.hs(rev, "SUPABASE_SIN_RLS"))

    def test_rls_salta_con_supabase(self):
        sql = "CREATE TABLE reservas (id bigint primary key, nombre text);\n"
        for i, extra in enumerate(({"requirements.txt": "supabase==2.5.0\n"}, {"pyproject.toml": "[project]\ndependencies = ['supabase>=2']\n"},
                                   {"package.json": '{"dependencies": {"@supabase/supabase-js": "2.45.0"}}\n'},
                                   {"supabase/config.toml": "project_id = 'x'\n"}, {".env.example": "SUPABASE_URL=https://x.supabase.co\n"})):
            rev = self.revisar(f"rlss{i}", {"db/esquema.sql": sql, **extra})
            self.assertTrue(self.hs(rev, "SUPABASE_SIN_RLS"), extra)
        rev = self.revisar("rlss5", {"db/esquema.sql": "CREATE TABLE notas (id bigint, uid uuid default auth.uid());\n"})
        self.assertTrue(self.hs(rev, "SUPABASE_SIN_RLS"))
        rev = self.revisar("rlss6", {"db/esquema.sql": "CREATE TABLE perfiles (id uuid references auth.users(id));\n"})
        self.assertTrue(self.hs(rev, "SUPABASE_SIN_RLS"))

    # ---- falso positivo: IDOR con auxiliar de pertenencia que recibe al usuario
    def test_idor_con_auxiliar_de_pertenencia_no_salta(self):
        for i, (aux, usr) in enumerate((("_obtener_chat_participante", 'usuario["uid"]'), ("obtener_chat_propietario", "usuario.id"),
                                        ("verificar_chat", "usuario"), ("_comprobar_acceso", 'usuario["uid"]'), ("exigir_chat", "uid=usuario.id"),
                                        ("cargar_chat_owner", "current_user"))):
            self.limpio("IDOR_SIN_PROPIETARIO", CAB_FASTAPI + "@app.get('/chats/{chat_id}')\ndef leer(chat_id: int, usuario=Depends(get_current_user)):\n"
                        f"    chat = {aux}(chat_id, {usr})\n    return session.get(Item, chat_id)\n", f"idoraux{i}")

    def test_idor_con_auxiliar_sin_usuario_o_cualquiera_salta(self):
        for i, llamada in enumerate(("_obtener_chat_participante(chat_id)", "verificar_chat(chat_id)", "_obtener_chat(chat_id)",
                                     "_obtener_chat(chat_id, usuario['uid'])", "cargar(chat_id, 5)")):
            self.salta("IDOR_SIN_PROPIETARIO", CAB_FASTAPI + "@app.get('/chats/{chat_id}')\ndef leer(chat_id: int, usuario=Depends(get_current_user)):\n"
                       f"    chat = {llamada}\n    return session.get(Item, chat_id)\n", f"idorsin{i}")

    # ---- falsos positivos vistos en Cerca (16/12)
    def test_docs_flet_arreglada_despues_no_salta(self):
        base = "import flet_fastapi\nfrom fastapi import FastAPI\n\napp = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)\n"
        self.limpio("DOCS_EXPUESTOS", base + "flet_app = flet_fastapi.app(principal)\n"
                    "_RUTAS_DOCS_FLET = frozenset({'/docs', '/redoc', '/openapi.json', '/docs/oauth2-redirect', '/oauth_callback'})\n"
                    "flet_app.router.routes[:] = [r for r in flet_app.router.routes if getattr(r, 'path', None) not in _RUTAS_DOCS_FLET]\n"
                    "flet_app.docs_url = flet_app.redoc_url = flet_app.openapi_url = None\napp.mount('/panel', flet_app)\n", "dxc1")
        self.limpio("DOCS_EXPUESTOS", base + "sub = flet_fastapi.app(principal)\nsub.docs_url = None\nsub.openapi_url = None\napp.mount('/panel', sub)\n", "dxc2")
        self.limpio("DOCS_EXPUESTOS", base + "sub = flet_fastapi.app(principal)\nRUTAS = {'/docs', '/openapi.json'}\n"
                    "sub.router.routes[:] = [r for r in sub.router.routes if r.path not in RUTAS]\napp.mount('/panel', sub)\n", "dxc3")
        # arreglada solo a medias (falta openapi_url) o sin arreglar: sigue saltando
        self.salta("DOCS_EXPUESTOS", base + "sub = flet_fastapi.app(principal)\nsub.docs_url = None\napp.mount('/panel', sub)\n", "dxc4")

    def test_regex_clase_sin_cuantificador_fuera_no_salta(self):
        self.limpio("REGEX_SIN_TOPE", "import re\n\nFIN = re.compile(r'[a-z0-9._%+-]\\Z', re.I)\n", "rec1")

    def test_regex_anclada_no_salta_y_sin_anclar_si(self):
        self.limpio("REGEX_SIN_TOPE", "import re\n\nHOST = re.compile(r\"^(\\[[0-9A-Fa-f:.]+\\]|[A-Za-z0-9._~%!$&'()*+,;=-]+)(:[0-9]{1,5})?$\")\n\n\n"
                    "def ok(h):\n    return HOST.match(h)\n", "rec2")
        self.limpio("REGEX_SIN_TOPE", "import re\n\nX = re.compile(r'\\A[a-z0-9._%+-]+@x')\nY = re.compile(r'(^[a-z0-9._%+-]+@x)')\n", "rec3")
        self.salta("REGEX_SIN_TOPE", "import re\n\nEMAIL = re.compile(r'[a-z0-9._%+-]+@x')\n", "rec4")

    def test_regex_peligrosa_no_avisa_si_el_archivo_recorta_o_pone_tope(self):
        pat = "import re\n\nX = re.compile(r'clave\\s*[:\\-]?\\s*(\\w+)')\n\n\n"
        self.limpio("REGEX_SIN_TOPE", "MAX_TEXTO = 5000\n" + pat + "def f(t):\n    t = str(t or '')[:MAX_TEXTO]\n    return X.search(t)\n", "ret1")
        self.limpio("REGEX_SIN_TOPE", pat + "def f(t):\n    t = t[:5000]\n    return X.search(t)\n", "ret2")
        self.limpio("REGEX_SIN_TOPE", "MAX_T = 10\n" + pat + "def f(t):\n    if len(t) > MAX_T:\n        return None\n    return X.search(t)\n", "ret3")
        self.salta("REGEX_SIN_TOPE", pat + "def f(t):\n    return X.search(t.strip())\n", "ret4")  # sin tope en el archivo: sigue saltando

    # ---- excepciones con motivo (igual que en las reglas antiguas)
    def test_excepcion_con_motivo(self):
        codigo = "SECRET_KEY = 'changeme'\n"
        rev = self.revisar("exc_sd", {"api/ajustes.py": codigo},
                           "SECRETO_DEBIL api/ajustes.py # clave de pruebas del entorno local, nunca se despliega\n")
        self.assertFalse(self.hs(rev, "SECRETO_DEBIL"))
        self.assertEqual(len(rev.excepciones_aplicadas), 1)
        self.assertIn("pruebas del entorno local", rev.excepciones_aplicadas[0].excepcion)
        self.assertEqual(rev.n_bloquea(), 0)

    def test_excepcion_sin_motivo_se_ignora(self):
        rev = self.revisar("exc_sd2", {"api/ajustes.py": "SECRET_KEY = 'changeme'\n"}, "SECRETO_DEBIL api/ajustes.py\n")
        self.assertTrue(self.hs(rev, "SECRETO_DEBIL"))
        self.assertEqual(rev.excepciones_aplicadas, [])

    # ---- ejemplos completos
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.malo = rc.revisar(ej.generar_api_malo(cls.tmp / "api_malo"), externas=False)
        cls.limpio_ej = rc.revisar(ej.generar_api_limpio(cls.tmp / "api_limpio"), externas=False)

    def test_api_malo_dispara_todas_las_reglas(self):
        ids = {h.regla for h in self.malo.hallazgos}
        for r in REGLAS_ENDURECIMIENTO:
            self.assertIn(r, ids, r)
        bloquea = {h.regla for h in self.malo.hallazgos if h.grado == "BLOQUEA"}
        self.assertTrue({"CORS_CREDENCIALES", "SECRETO_DEBIL", "XFF_COMODIN"} <= bloquea)

    def test_api_limpio_sin_ninguna_regla_de_endurecimiento_ni_bloquea(self):
        self.assertEqual([(h.regla, h.archivo, h.linea) for h in self.limpio_ej.hallazgos if h.regla in REGLAS_ENDURECIMIENTO], [])
        self.assertEqual(self.limpio_ej.n_bloquea(), 0)

    # ---- semgrep (solo si esta instalado; sin red, solo reglas propias)
    @unittest.skipUnless(shutil.which("semgrep") or list((Path.home() / ".local" / "bin").glob("semgrep*")), "semgrep no instalado")
    def test_semgrep_reglas_propias(self):
        import os
        base = Path(os.environ.get("NOVA_SEMGREP_TMP") or rc.tmp_semgrep_por_defecto())
        if " " in str(base):
            self.skipTest("NOVA_SEMGREP_TMP con espacios (semgrep falla en Windows)")
        base.mkdir(parents=True, exist_ok=True)
        c = Path(tempfile.mkdtemp(prefix="sg_", dir=base))  # ruta sin espacios
        try:
            ej.generar_api_malo(c / "api_malo")
            rev = rc.revisar(c / "api_malo", externas=True, escribir=False)
            estado = dict(rev.herramientas).get("semgrep (reglas propias)", "")
            if estado != "corrio":
                self.skipTest(f"semgrep no pudo correr: {estado}")
            ids = {h.regla for h in rev.hallazgos}
            for r in REGLAS_SEMGREP_PROPIAS:
                self.assertIn(r, ids, r)
                self.assertNotIn(r, rev.no_comprobado)
        finally:
            shutil.rmtree(c, ignore_errors=True)


# ======================================================================================= PHP / Laravel (17/12)
REGLAS_PHP_NUEVAS = ("APP_KEY_EN_REPO", "BLADE_SIN_ESCAPAR", "ASIGNACION_MASIVA", "RUTA_ESCRITURA_SIN_AUTH", "PHP_EJECUCION_PELIGROSA",
                     "PHP_ENTRADA_DIRECTA", "SUBIDA_PHP_INSEGURA", "PHP_TLS_DESACTIVADO", "PHP_ARCHIVO_EXPUESTO", "FRAMEWORK_SIN_SOPORTE", "JWT_INSEGURO", "RUTA_API_SIN_THROTTLE")
REGLAS_PHP_REUSADAS = ("DEBUG_ACTIVO", "SQL_CONCATENADO", "IDOR_SIN_PROPIETARIO", "LOGIN_SIN_LIMITE", "XFF_COMODIN", "CORS_CREDENCIALES",
                       "HASH_DEBIL", "COOKIE_SIN_FLAGS", "LOCKFILE")
SEMGREP_PHP = ("SEMGREP_PHP_DESERIALIZACION", "SEMGREP_PHP_SQL", "SEMGREP_PHP_ASIGNACION_MASIVA")
# regla -> grado que debe tener al menos un hallazgo en la trampa
GRADO_TRAMPA = {"APP_KEY_EN_REPO": "BLOQUEA", "BLADE_SIN_ESCAPAR": "AVISA", "ASIGNACION_MASIVA": "BLOQUEA", "RUTA_ESCRITURA_SIN_AUTH": "AVISA",
                "PHP_EJECUCION_PELIGROSA": "BLOQUEA", "PHP_ENTRADA_DIRECTA": "BLOQUEA", "SUBIDA_PHP_INSEGURA": "AVISA",
                "PHP_TLS_DESACTIVADO": "AVISA", "PHP_ARCHIVO_EXPUESTO": "BLOQUEA", "FRAMEWORK_SIN_SOPORTE": "AVISA", "JWT_INSEGURO": "BLOQUEA", "RUTA_API_SIN_THROTTLE": "AVISA",
                "DEBUG_ACTIVO": "BLOQUEA", "SQL_CONCATENADO": "BLOQUEA", "IDOR_SIN_PROPIETARIO": "AVISA", "LOGIN_SIN_LIMITE": "AVISA",
                "XFF_COMODIN": "BLOQUEA", "CORS_CREDENCIALES": "BLOQUEA", "HASH_DEBIL": "BLOQUEA", "COOKIE_SIN_FLAGS": "AVISA", "LOCKFILE": "AVISA"}


class TestLaravel(Base):
    """trampa_laravel: cada regla salta en la trampa y NO salta en la version limpia (ni en vendor/, storage/, tests/, .env.example)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.malo = rc.revisar(gl.generar_laravel_malo(cls.tmp / "laravel_malo"), externas=False)
        cls.limpio = rc.revisar(gl.generar_laravel_limpio(cls.tmp / "laravel_limpio"), externas=False)

    def hs(self, rev, regla):
        return [h for h in rev.hallazgos if h.regla == regla]

    def proyecto(self, nombre, archivos, excepciones=None):
        c = self.carpeta(nombre)
        for rel, txt in archivos.items():
            p = c / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(txt, encoding="utf-8")
        if excepciones:
            (c / ".revisor_excepciones").write_text(excepciones, encoding="utf-8")
        return rc.revisar(c, externas=False, escribir=False)

    def test_ids_en_reglas_y_en_matriz(self):
        usadas = MN.reglas_usadas()
        for r in REGLAS_PHP_NUEVAS + SEMGREP_PHP:
            self.assertIn(r, rc.REGLAS, r)
            self.assertIn(r, usadas, r)

    def test_trampa_dispara_cada_regla_con_su_grado(self):
        for regla, grado in GRADO_TRAMPA.items():
            hs = [h for h in self.hs(self.malo, regla) if h.archivo != "."]
            self.assertTrue(hs, f"{regla} deberia saltar en trampa_laravel")
            self.assertIn(grado, {h.grado for h in hs}, f"{regla}: grado esperado {grado}, hay {sorted({h.grado for h in hs})}")
        self.assertGreaterEqual(self.malo.n_bloquea(), 10)

    def test_trampa_localiza_los_fallos_en_el_archivo_correcto(self):
        donde = {(h.regla, h.archivo) for h in self.malo.hallazgos}
        for par in (("APP_KEY_EN_REPO", ".env"), ("DEBUG_ACTIVO", ".env"), ("DEBUG_ACTIVO", "config/app.php"), ("CORS_CREDENCIALES", "config/cors.php"),
                    ("COOKIE_SIN_FLAGS", "config/session.php"), ("XFF_COMODIN", "bootstrap/app.php"), ("ASIGNACION_MASIVA", "app/Models/Nota.php"),
                    ("BLADE_SIN_ESCAPAR", "resources/views/notas/show.blade.php"), ("PHP_ARCHIVO_EXPUESTO", "public/phpinfo.php"),
                    ("RUTA_ESCRITURA_SIN_AUTH", "routes/web.php"), ("LOGIN_SIN_LIMITE", "routes/web.php"), ("LOCKFILE", "composer.json"),
                    ("SQL_CONCATENADO", "app/Http/Controllers/NotaController.php"), ("HASH_DEBIL", "app/Http/Controllers/NotaController.php")):
            self.assertIn(par, donde, par)
        # los dos SQL (DB::select y ::whereRaw) y los 3 fallos de ejecucion (shell_exec, unserialize, include)
        self.assertEqual(len(self.hs(self.malo, "SQL_CONCATENADO")), 2)
        self.assertEqual(len(self.hs(self.malo, "PHP_EJECUCION_PELIGROSA")), 3)
        self.assertEqual(len(self.hs(self.malo, "ASIGNACION_MASIVA")), 3)  # $guarded=[] + Nota::create + Comentario::create

    def test_trampa_no_enseña_el_valor_de_la_app_key(self):
        clave = gl.APP_KEY_FALSA
        for h in self.malo.hallazgos:
            self.assertNotIn(clave[7:], h.mensaje)

    def test_limpia_no_dispara_ninguna_regla_php_ni_bloquea(self):
        todas = REGLAS_PHP_NUEVAS + REGLAS_PHP_REUSADAS + SEMGREP_PHP
        self.assertEqual([(h.regla, h.grado, h.archivo, h.linea) for h in self.limpio.hallazgos if h.regla in todas and h.grado != "NOTA"], [])
        self.assertEqual(self.limpio.n_bloquea(), 0)
        self.assertFalse([h for h in self.limpio.hallazgos if h.regla == "SECRETO"], "el escaner de entropia no debe dar AVISA en codigo PHP normal")

    def test_limpia_el_env_local_ignorado_solo_da_nota(self):
        hs = [h for h in self.limpio.hallazgos if h.archivo == ".env"]
        self.assertEqual([(h.regla, h.grado) for h in hs], [("DEBUG_ACTIVO", "NOTA")])

    def test_sin_externas_semgrep_php_queda_sin_comprobar(self):
        for r in SEMGREP_PHP:
            self.assertIn(r, self.malo.no_comprobado)

    # ---- casos pequenos: lo que NO debe saltar
    def test_env_example_y_placeholders_no_cuentan(self):
        rev = self.proyecto("lv_example", {".env.example": "APP_DEBUG=true\nAPP_KEY=base64:" + "A" * 44 + "\nSESSION_SECURE_COOKIE=false\n",
                                           ".gitignore": ".env\n", ".env": "APP_KEY=\nAPP_DEBUG=false\n"})
        self.assertEqual([h.regla for h in rev.hallazgos if h.regla in ("DEBUG_ACTIVO", "APP_KEY_EN_REPO", "COOKIE_SIN_FLAGS")], [])

    def test_env_de_produccion_con_debug_bloquea_aunque_este_ignorado(self):
        rev = self.proyecto("lv_prod", {".gitignore": ".env*\n", ".env.production": "APP_DEBUG=true\n"})
        self.assertEqual([(h.regla, h.grado) for h in rev.hallazgos if h.regla == "DEBUG_ACTIVO"], [("DEBUG_ACTIVO", "BLOQUEA")])

    def test_vendor_storage_tests_y_comentarios_no_cuentan(self):
        rev = self.proyecto("lv_fuera", {
            "composer.json": '{"require": {"laravel/framework": "^12.0"}}', "composer.lock": "{}",
            "vendor/x/y/Z.php": "<?php\nunserialize($a);\nDB::raw(\"x $y\");\n$g = [];\nprotected $guarded = [];\n",
            "storage/framework/views/v.php": "<?php\nunserialize($c);\n",
            "tests/Feature/AlgoTest.php": "<?php\nunserialize($c);\nNota::create($request->all());\n",
            "app/Servicio.php": "<?php\n// unserialize($x); include $y;\n# unserialize($z);\n/* include $w; */\nfunction ok() { return 1; }\n"})
        self.assertEqual([h.regla for h in rev.hallazgos if h.regla in REGLAS_PHP_NUEVAS + REGLAS_PHP_REUSADAS], [])

    def test_php_seguro_parecido_no_salta(self):
        rev = self.proyecto("lv_seguro", {
            "composer.json": '{"require": {"laravel/framework": "^12.0"}}', "composer.lock": "{}",
            "app/Models/Nota.php": "<?php\nclass Nota extends Model { protected $fillable = ['t']; protected $guarded = ['id']; }\n",
            "app/Http/Controllers/C.php": (
                "<?php\nclass C extends Controller {\n"
                "  public function a(Request $request) {\n"
                "    $pdo->exec('DELETE FROM t'); $x = $this->exec(1); $y = Foo::system(2);\n"  # metodos, no funciones peligrosas
                "    $a = DB::raw('count(*) as total'); $b = Nota::whereRaw('t = ?', [$request->q]);\n"
                "    $c = DB::select('select 1'); Nota::create($request->validated()); Nota::create($request->all());\n"
                "    $d = unserialize($s, ['allowed_classes' => false]); $e = include __DIR__ . '/x.php';\n"
                "    return Hash::make($request->password);\n  }\n"
                "  public function exec($x) { return $x; }\n}\n"),
            "resources/views/v.blade.php": "{{ $a }}\n{!! e($b) !!}\n{!! $items->links() !!}\n{{-- {!! $c !!} --}}\n"})
        self.assertEqual([(h.regla, h.archivo, h.linea) for h in rev.hallazgos if h.regla in REGLAS_PHP_NUEVAS + REGLAS_PHP_REUSADAS], [])

    def test_ruta_con_auth_en_grupo_o_cadena_o_controlador_no_salta(self):
        rev = self.proyecto("lv_rutas", {
            "app/Http/Controllers/PController.php": "<?php\nclass PController extends Controller { public function __construct() { $this->middleware('auth'); } }\n",
            "routes/web.php": (
                "<?php\nRoute::middleware('auth')->group(function () {\n  Route::post('/a', fn() => 1);\n  Route::delete('/b', fn() => 1);\n});\n"
                "Route::post('/c', fn() => 1)->middleware(['auth', 'verified']);\n"
                "Route::put('/d', [PController::class, 'x']);\nRoute::post('/logout', fn() => 1);\nRoute::post('/stripe/webhook', fn() => 1);\n"
                "Route::get('/publica', fn() => 1);\n")})
        self.assertEqual([h for h in rev.hallazgos if h.regla == "RUTA_ESCRITURA_SIN_AUTH"], [])
        rev = self.proyecto("lv_rutas2", {"routes/web.php": "<?php\nRoute::post('/a', fn() => 1);\nRoute::patch('/b', fn() => 1)->middleware('throttle:5,1');\n"})
        self.assertEqual(len([h for h in rev.hallazgos if h.regla == "RUTA_ESCRITURA_SIN_AUTH"]), 2)

    def test_login_con_throttle_o_ratelimiter_no_salta(self):
        rev = self.proyecto("lv_login1", {"routes/web.php": "<?php\nRoute::post('/login', fn() => 1)->middleware('throttle:5,1');\n"})
        self.assertFalse(self.hs(rev, "LOGIN_SIN_LIMITE"))
        rev = self.proyecto("lv_login2", {"routes/web.php": "<?php\nRoute::post('/register', fn() => 1);\n",
                                          "app/Http/Requests/LoginRequest.php": "<?php\nclass LoginRequest { function a() { RateLimiter::tooManyAttempts($k, 5); } }\n"})
        self.assertFalse(self.hs(rev, "LOGIN_SIN_LIMITE"))
        rev = self.proyecto("lv_login3", {"routes/web.php": "<?php\nRoute::post('/register', fn() => 1);\n"})
        self.assertEqual(len(self.hs(rev, "LOGIN_SIN_LIMITE")), 1)

    def test_idor_authorize_policy_o_ambito_del_usuario_no_salta(self):
        rev = self.proyecto("lv_idor", {"app/Http/Controllers/N.php": (
            "<?php\nclass N extends Controller {\n"
            "  public function a($id) { $n = Nota::findOrFail($id); $this->authorize('view', $n); return $n; }\n"
            "  public function b(Request $request, $id) { return $request->user()->notas()->findOrFail($id); }\n"
            "  public function c($id) { $n = Nota::find($id); abort_unless($n->user_id === auth()->id(), 403); return $n; }\n"
            "  public function d(Nota $nota) { $this->verificarPropietario($nota); return $nota; }\n}\n")})
        self.assertEqual(self.hs(rev, "IDOR_SIN_PROPIETARIO"), [])
        rev = self.proyecto("lv_idor2", {"app/Http/Controllers/N.php": "<?php\nclass N extends Controller {\n  public function a($id) { return Nota::findOrFail($id); }\n}\n"})
        self.assertEqual(len(self.hs(rev, "IDOR_SIN_PROPIETARIO")), 1)
        rev = self.proyecto("lv_idor3", {"app/Http/Controllers/N.php": "<?php\nclass N extends Controller {\n  public function __construct() { $this->authorizeResource(Nota::class); }\n"
                                                                    "  public function a($id) { return Nota::findOrFail($id); }\n}\n"})
        self.assertEqual(self.hs(rev, "IDOR_SIN_PROPIETARIO"), [])

    def test_trustproxies_y_cors(self):
        rev = self.proyecto("lv_tp", {"bootstrap/app.php": "<?php\n$m->trustProxies(at: ['10.0.0.0/8']);\n// $m->trustProxies(at: '*');\n",
                                      "config/cors.php": "<?php\nreturn ['allowed_origins' => ['*'], 'supports_credentials' => false];\n"})
        self.assertEqual(self.hs(rev, "XFF_COMODIN"), [])
        self.assertEqual([h.grado for h in self.hs(rev, "CORS_ABIERTO")], ["NOTA"])
        self.assertEqual(self.hs(rev, "CORS_CREDENCIALES"), [])
        rev = self.proyecto("lv_tp2", {"app/Http/Middleware/TrustProxies.php": "<?php\nclass TrustProxies { protected $proxies = '*'; }\n"})
        self.assertEqual(len(self.hs(rev, "XFF_COMODIN")), 1)

    def test_subidas(self):
        rev = self.proyecto("lv_sub", {"app/Http/Controllers/U.php": (
            "<?php\nclass U { function a($request) {\n"
            "  $request->validate(['f' => 'required|file|mimes:pdf|max:100', 'i' => ['image', 'mimes:png']]);\n"
            "  $request->file('f')->store('docs'); $request->file('f')->store('docs', 'local');\n} }\n")})
        self.assertEqual(self.hs(rev, "SUBIDA_PHP_INSEGURA"), [])

    def test_excepcion_con_motivo_apaga_el_bloqueo_php(self):
        rev = self.proyecto("lv_exc", {"app/S.php": "<?php\nfunction f($c) { return unserialize($c); }\n"},
                            "PHP_EJECUCION_PELIGROSA app/S.php # comando fijo validado, revisado el 17/12\n")
        self.assertEqual(self.hs(rev, "PHP_EJECUCION_PELIGROSA"), [])
        self.assertEqual(len(rev.excepciones_aplicadas), 1)

    def test_framework_sin_soporte_y_lockfile(self):
        rev = self.proyecto("lv_ver", {"composer.json": '{"require": {"laravel/framework": "^11.31"}}'})
        self.assertEqual(len(self.hs(rev, "FRAMEWORK_SIN_SOPORTE")), 1)
        self.assertEqual(len(self.hs(rev, "LOCKFILE")), 1)
        rev = self.proyecto("lv_ver2", {"composer.json": '{"require": {"laravel/framework": "^12.0|^13.0"}}', "composer.lock": "{}"})
        self.assertEqual(self.hs(rev, "FRAMEWORK_SIN_SOPORTE") + self.hs(rev, "LOCKFILE"), [])

    def test_jwt(self):
        mal = {"a.php": "<?php\n$x = JWT::decode($t, $k);\n", "b.php": "<?php\n$x = JWT::decode($t, new Key($pub, 'RS256'), ['HS256', 'RS256']);\n",
               "c.php": "<?php\n$x = JWT::decode($t, new Key('un-secreto-largo-pero-escrito', 'HS256'));\n",
               "d.php": "<?php\nuse Firebase\\JWT\\JWT;\n$p = ['alg' => 'none'];\n", "e.php": "<?php\n$x = JWT::encode($p, 'secreto-fijo-1234', 'HS256');\n",
               "f.php": "<?php\nuse Firebase\\JWT\\JWT;\n$jwtSecret = 'secreto-fijo-1234';\n"}
        for i, (n, cod) in enumerate(mal.items()):
            rev = self.proyecto(f"jwt_m{i}", {"app/" + n: cod})
            hs = self.hs(rev, "JWT_INSEGURO")
            self.assertTrue(hs and all(h.grado == "BLOQUEA" for h in hs), f"JWT_INSEGURO deberia saltar en {n}")
        bien = {"a.php": "<?php\n$x = JWT::decode($t, new Key(config('jwt.secret'), 'HS256'));\n",
                "b.php": "<?php\n$x = JWT::decode($t, $k, ['HS256']);\n", "c.php": "<?php\n$x = JWT::decode($t, new Key($pub, 'RS256'));\n",
                "d.php": "<?php\n$x = JWT::encode($p, config('jwt.secret'), 'HS256');\n// alg none no\n"}
        for i, (n, cod) in enumerate(bien.items()):
            self.assertEqual(self.hs(self.proyecto(f"jwt_b{i}", {"app/" + n: cod}), "JWT_INSEGURO"), [], n)
        rev = self.proyecto("jwt_env", {".env": "JWT_SECRET=" + "k9Zq" * 10 + "\n", ".env.example": "JWT_SECRET=\n"})
        self.assertEqual([h.archivo for h in self.hs(rev, "JWT_INSEGURO")], [".env"])
        rev = self.proyecto("jwt_env2", {".gitignore": ".env\n", ".env": "JWT_SECRET=corto\n"})
        self.assertEqual([h.grado for h in self.hs(rev, "JWT_INSEGURO")], ["AVISA"])
        rev = self.proyecto("jwt_env3", {".gitignore": ".env\n", ".env": "JWT_SECRET=" + "k9Zq" * 10 + "\n"})
        self.assertEqual(self.hs(rev, "JWT_INSEGURO"), [])

    def test_throttle_en_api_y_polling(self):
        rev = self.proyecto("thr1", {"routes/api.php": "<?php\nRoute::get('/notas', fn() => 1);\nRoute::post('/notas', fn() => 1);\n",
                                     "routes/web.php": "<?php\nRoute::get('/chat/ultimos-mensajes', fn() => 1);\nRoute::get('/inicio', fn() => 1);\n"})
        self.assertEqual(sorted((h.archivo, h.linea) for h in self.hs(rev, "RUTA_API_SIN_THROTTLE")),
                         [("routes/api.php", 2), ("routes/api.php", 3), ("routes/web.php", 2)])
        rev = self.proyecto("thr2", {"routes/api.php": "<?php\nRoute::get('/notas', fn() => 1)->middleware('throttle:60,1');\n"
                                                       "Route::middleware('throttle:api')->group(function () { Route::get('/b', fn() => 1); });\n"})
        self.assertEqual(self.hs(rev, "RUTA_API_SIN_THROTTLE"), [])
        rev = self.proyecto("thr3", {"routes/api.php": "<?php\nRoute::get('/notas', fn() => 1);\n",
                                     "bootstrap/app.php": "<?php\n$m->throttleApi('60,1');\n"})
        self.assertEqual(self.hs(rev, "RUTA_API_SIN_THROTTLE"), [])
        rev = self.proyecto("thr4", {"routes/api.php": "<?php\nRoute::post('/login', fn() => 1);\n"})
        self.assertEqual(self.hs(rev, "RUTA_API_SIN_THROTTLE"), [])  # login lo trata LOGIN_SIN_LIMITE

    def test_proyecto_sin_php_no_activa_reglas_php(self):
        rev = self.proyecto("lv_nada", {"app.py": "x = 1\n"})
        self.assertFalse([r for r in SEMGREP_PHP if r in rev.no_comprobado], "sin PHP, semgrep-php no cuenta como 'sin comprobar'")
        self.assertEqual([h.regla for h in rev.hallazgos if h.regla in REGLAS_PHP_NUEVAS], [])

    @unittest.skipUnless(shutil.which("semgrep") or list((Path.home() / ".local" / "bin").glob("semgrep*")), "semgrep no instalado")
    def test_semgrep_reglas_php(self):
        import os
        base = Path(os.environ.get("NOVA_SEMGREP_TMP") or rc.tmp_semgrep_por_defecto())
        if " " in str(base):
            self.skipTest("NOVA_SEMGREP_TMP con espacios (semgrep falla en Windows)")
        base.mkdir(parents=True, exist_ok=True)
        c = Path(tempfile.mkdtemp(prefix="sgphp_", dir=base))
        try:
            malo = rc.revisar(gl.generar_laravel_malo(c / "malo"), externas=True, escribir=False)
            limpio = rc.revisar(gl.generar_laravel_limpio(c / "limpio"), externas=True, escribir=False)
            if dict(malo.herramientas).get("semgrep (reglas propias)", "") != "corrio":
                self.skipTest("semgrep no pudo correr: " + dict(malo.herramientas).get("semgrep (reglas propias)", ""))
            ids = {h.regla for h in malo.hallazgos}
            for r in SEMGREP_PHP:
                self.assertIn(r, ids, r)
                self.assertNotIn(r, malo.no_comprobado)
            self.assertEqual([h.regla for h in limpio.hallazgos if h.regla in SEMGREP_PHP], [])
            self.assertEqual(dict(limpio.herramientas).get("semgrep (reglas propias)"), "corrio")
        finally:
            shutil.rmtree(c, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
