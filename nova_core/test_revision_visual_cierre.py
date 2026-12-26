"""
Tests del cierre de revision visual (20/12/2026, Claude, modos de trabajo): nova_verificacion.revision_turno /
decidir_revision / mensaje_revision + nova_hook_turno.revisar_visual, con transcripts falsos.
Ejecutar:  python test_revision_visual_cierre.py   (estado y telemetria aislados en una carpeta temporal)
"""

import os as _os
_os.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import nova_hook_turno as ht  # noqa: E402
import nova_verificacion as nv  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="rv_cierre_"))
EVENTOS: list[dict] = []
ht.apuntar = EVENTOS.append
ht.ESTADO = TMP / "turno_estado.json"
(TMP / "web").mkdir()
WEB = str(TMP / "web")
CAP1 = str(TMP / "web" / "capturas" / "guia__sec_1_hero.png")
CAP2 = str(TMP / "web" / "capturas" / "guia__sec_2_tarjetas.png")
CAP3 = str(TMP / "web" / "capturas" / "otra__sec_1_hero.png")
REVISAR = '& $env:NOVA_PYTHON "C:\\nova\\antigravity\\herramientas\\revision_visual\\revisar.py" "' + WEB + '"'
FALLOS: list[str] = []
_n = [0]


def check(nombre: str, ok: bool, detalle: str = "") -> None:
    print(("OK  " if ok else "FALLO ") + nombre + ("" if ok else f"  -> {detalle}"))
    if not ok:
        FALLOS.append(nombre)


class Tr:
    def __init__(self) -> None:
        _n[0] += 1
        self.ruta = TMP / f"tr_{_n[0]}.jsonl"
        self.ruta.write_text("", encoding="utf-8")
        self.i = 0

    def _add(self, o: dict) -> None:
        o["step_index"] = self.i
        self.i += 1
        with self.ruta.open("a", encoding="utf-8") as f:
            f.write(json.dumps(o, ensure_ascii=False, separators=(",", ":")) + "\n")

    def usuario(self, t: str) -> None:
        self._add({"source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE", "content": t})

    def llama(self, nombre: str, args: dict, texto: str = "") -> None:
        self._add({"source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE", "content": texto,
                   "tool_calls": [{"name": nombre, "args": args}]})

    def salida(self, c: str) -> None:
        self._add({"source": "MODEL", "type": "GENERIC", "status": "DONE", "content": c})

    def fin(self, t: str = "Listo, ya esta.") -> None:
        self._add({"source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE", "content": t})

    def escribe(self, nombre: str) -> None:
        self.llama("write_to_file", {"TargetFile": str(TMP / "web" / nombre)})

    def revisa(self, secciones: bool, caps=(CAP1, CAP2, CAP3), incs=()) -> None:
        cmd = REVISAR + (" --secciones --tocados guia.html" if secciones else "")
        self.llama("run_command", {"CommandLine": cmd})
        if not secciones:
            self.salida("VEREDICTO: OK\nInforme: " + WEB + os.sep + "informe.md")
            return
        caps = list(caps)
        js = {"revision_visual": "OK", "informe": WEB + os.sep + "informe.md", "capturas_secciones": caps, "incidencias": list(incs)}
        self.salida("VEREDICTO: OK\nPara cerrar el QA visual abre con read_file estas capturas: " + ", ".join(caps) + "\n"
                    + json.dumps(js, ensure_ascii=False))

    def abre(self, ruta: str) -> None:
        self.llama("read_file", {"AbsolutePath": ruta})


def cierre(tr: Tr, pedido: str = "arregla la guia", conv: str = "c1"):
    return ht.revisar_visual({"transcriptPath": str(tr.ruta), "conversationId": conv, "lastUserInput": pedido})


# 1. solo backend -> sin freno
tr = Tr(); tr.usuario("arregla la guia")
tr.llama("write_to_file", {"TargetFile": str(TMP / "web" / "server.js")})
tr.llama("write_to_file", {"TargetFile": str(TMP / "web" / "routes" / "api.js")})
tr.fin()
check("solo server.js y routes/*.js -> sin freno", cierre(tr, conv="c-back") == {})
check("...y no cuentan como web", nv.revision_turno(str(tr.ruta))["web"] == [])

# 1b. backend + vista: solo la vista cuenta
tr = Tr(); tr.usuario("arregla la guia"); tr.llama("write_to_file", {"TargetFile": str(TMP / "web" / "server.js")}); tr.escribe("guia.html"); tr.fin()
info = nv.revision_turno(str(tr.ruta))
check("server.js + guia.html -> web = solo guia.html", [Path(x).name for x in info["web"]] == ["guia.html"], str(info["web"]))

# 2. sin revisar -> freno de siempre
tr = Tr(); tr.usuario("arregla la guia"); tr.escribe("guia.html"); tr.fin()
r = cierre(tr, conv="c-nada")
check("web cambiada y sin revisar -> continue (mensaje clasico)", r.get("decision") == "continue" and "SIN MIRARLO" in r["reason"], str(r))

# 3. revisar SIN --secciones
tr = Tr(); tr.usuario("arregla la guia"); tr.escribe("guia.html"); tr.revisa(False); tr.fin()
r = cierre(tr, conv="c-sinsec")
check("revisar sin --secciones -> continue pidiendo --secciones --tocados guia.html",
      r.get("decision") == "continue" and "--secciones --tocados guia.html" in r["reason"], str(r))

# 4. con --secciones y sin abrir pngs
tr = Tr(); tr.usuario("arregla la guia"); tr.escribe("guia.html"); tr.revisa(True, incs=[{"tipo": "hermanas_desiguales", "pagina": "guia.html"}]); tr.fin()
r = cierre(tr, conv="c-sec")
check("con --secciones y sin abrir capturas -> continue con rutas de la pagina tocada",
      r.get("decision") == "continue" and CAP1 in r["reason"] and CAP2 in r["reason"] and CAP3 not in r["reason"]
      and "read_file" in r["reason"] and "mismo ancho" in r["reason"], str(r))
check("...y menciona hermanas_desiguales", "hermanas_desiguales" in r["reason"] and "guia.html" in r["reason"], str(r))

# 5. abriendo las capturas -> sin freno
tr = Tr(); tr.usuario("arregla la guia"); tr.escribe("guia.html"); tr.revisa(True); tr.abre(CAP1); tr.fin()
check("abriendo al menos una captura de la pagina tocada -> sin freno", cierre(tr, conv="c-ok") == {})

# 5b. abre solo la de otra pagina -> sigue frenando
tr = Tr(); tr.usuario("arregla la guia"); tr.escribe("guia.html"); tr.revisa(True); tr.abre(CAP3); tr.fin()
check("abre solo captura de otra pagina -> continue", cierre(tr, conv="c-otra").get("decision") == "continue")

# 5c. css tocado (sin pagina): valen todas las capturas
tr = Tr(); tr.usuario("arregla estilos"); tr.escribe("estilos.css"); tr.revisa(True); tr.fin()
r = cierre(tr, conv="c-css")
check("css tocado: pide abrir capturas (todas)", r.get("decision") == "continue" and CAP3 in r["reason"], str(r))

# 5d. salida ausente del transcript: se lee revision_visual.json
(TMP / "web" / "capturas").mkdir(exist_ok=True)
(TMP / "web" / "capturas" / "revision_visual.json").write_text(json.dumps({"capturas_secciones": [CAP1], "incidencias": []}), encoding="utf-8")
tr = Tr(); tr.usuario("arregla la guia"); tr.escribe("guia.html")
tr.llama("run_command", {"CommandLine": REVISAR + " --secciones --tocados guia.html"})
tr.salida("VEREDICTO: OK\nInforme: " + WEB + os.sep + "informe.md"); tr.fin()
r = cierre(tr, conv="c-json")
check("sin la linea en la salida: lee revision_visual.json de la carpeta", r.get("decision") == "continue" and CAP1 in r["reason"], str(r))

# 6. tercera vez -> se suelta (2 maximo por mensaje)
tr = Tr(); tr.usuario("arregla la guia"); tr.escribe("guia.html"); tr.revisa(False); tr.fin()
a = cierre(tr, conv="c-bucle"); b = cierre(tr, conv="c-bucle"); c = cierre(tr, conv="c-bucle")
check("1a y 2a vez continue, 3a se suelta", a.get("decision") == "continue" and b.get("decision") == "continue" and c == {}, str((a, b, c)))

# 7. modificar tras revisar vuelve a pedir revision
tr = Tr(); tr.usuario("arregla la guia"); tr.escribe("guia.html"); tr.revisa(True); tr.abre(CAP1); tr.escribe("guia.html"); tr.fin()
check("cambio despues de revisar -> vuelve a frenar", cierre(tr, conv="c-reedit").get("decision") == "continue")

# 8. no dice listo / no_revises
tr = Tr(); tr.usuario("arregla la guia"); tr.escribe("guia.html"); tr.revisa(False); tr.fin("Sigo trabajando en ello.")
check("sin decir 'listo' no frena", cierre(tr, conv="c-nolisto") == {})
tr = Tr(); tr.usuario("no revises"); tr.escribe("guia.html"); tr.revisa(False); tr.fin()
check("'no revises' no frena", cierre(tr, pedido="no revises", conv="c-norev") == {})

print(f"\n{'OK' if not FALLOS else 'FALLOS: ' + str(len(FALLOS))}")
sys.exit(1 if FALLOS else 0)
