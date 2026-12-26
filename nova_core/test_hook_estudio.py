"""
Test del freno del estudio de diseno (05/12, Claude): nova_carriles.estudio_pendiente.
Aisla el estado de carriles en una carpeta temporal y crea webs en carpetas temporales con 'zona_pruebas' en la ruta.
Ejecutar:  python test_hook_estudio.py
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import nova_carriles as nc  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="t_estudio_"))
nc.ESTADO = TMP / "carriles.json"
ZONA = TMP / "zona_pruebas"
PASOS = nc.PASOS_ANTES_DE_CONSTRUIR
res = []
_n = [0]


def conv() -> str:
    _n[0] += 1
    return f"prueba-estudio-{_n[0]}"


def check(nombre: str, cond: bool) -> None:
    res.append(cond)
    print(("OK  " if cond else "FALLA  ") + nombre)


def estado(raiz: Path, hechos) -> None:
    d = raiz / "diseno"
    d.mkdir(parents=True, exist_ok=True)
    (d / "estado_estudio.json").write_text(
        json.dumps({"pasos": {p: {"hecho": True} for p in hechos}}), encoding="utf-8")


def archivo(ruta: Path) -> str:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("x", encoding="utf-8")
    return str(ruta)


# 1. html sin estudio: frena la 1.a vez y no la 2.a
c = conv()
a = archivo(ZONA / "web1" / "index.html")
m1 = nc.estudio_pendiente(c, a)
check("html sin estudio frena la 1.a vez", bool(m1) and "Primero el estudio de diseño" in m1 and "web.py diseno" in m1)
check("html sin estudio no frena la 2.a vez", nc.estudio_pendiente(c, a) is None)
check("otra conversacion vuelve a frenar", bool(nc.estudio_pendiente(conv(), a)))

# 2. tsx de Next a 3 niveles de package.json
web = ZONA / "next1" / "web"
(web).mkdir(parents=True, exist_ok=True)
(web / "package.json").write_text("{}", encoding="utf-8")
t = archivo(web / "src" / "components" / "sections" / "Hero.tsx")
m = nc.estudio_pendiente(conv(), t)
check("tsx de Next sin estudio frena", bool(m))
check("la raiz es la carpeta con package.json", bool(m) and str(web) in m)

# 3. estudio completo deja pasar
estado(web, PASOS)
check("con el estudio completo deja pasar", nc.estudio_pendiente(conv(), t) is None)

# 4. estudio a medias dice el paso que falta
web2 = ZONA / "web2"
archivo(web2 / "index.html")
estado(web2, ["eleccion", "direccion_arte"])
m = nc.estudio_pendiente(conv(), str(web2 / "css" / "estilo.css"))
check("estudio a medias dice el paso que falta (lista_planos)", bool(m) and "lista_planos" in m)

# 5. "sin estudio" libera (y se recuerda en la conversacion)
web3 = ZONA / "web3"
a3 = archivo(web3 / "index.html")
c3 = conv()
check("'sin estudio' libera", nc.estudio_pendiente(c3, a3, "hazlo sin estudio, rapido") is None)
check("la liberacion dura toda la conversacion", nc.estudio_pendiente(c3, str(web3 / "app.js"), "sigue") is None)

# 6. carpetas excluidas
check("node_modules\\x.js no frena", nc.estudio_pendiente(conv(), archivo(web / "node_modules" / "x.js")) is None)
web4 = ZONA / "web4"
archivo(web4 / "index.html")
check(".next\\x.js no frena", nc.estudio_pendiente(conv(), archivo(web4 / ".next" / "x.js")) is None)
check("dist\\x.js no frena", nc.estudio_pendiente(conv(), archivo(web4 / "dist" / "x.js")) is None)

# 7. fuera de MIS_PROYECTOS / zona_pruebas
fuera = TMP / "otra_carpeta" / "web"
check("ruta fuera de las zonas no frena", nc.estudio_pendiente(conv(), archivo(fuera / "index.html")) is None)

# 8. archivo dentro de diseno\
check("archivo dentro de diseno\\ no frena", nc.estudio_pendiente(conv(), archivo(web4 / "diseno" / "borrador.html")) is None)

# 9. extension no vigilada
check("un .md no frena", nc.estudio_pendiente(conv(), archivo(ZONA / "web5" / "index.html").replace("index.html", "nota.md")) is None)

# 20/12 (Claude, modos de trabajo): backend, negaciones, herencia por raiz y modos ticket/arreglo_urgente
web6 = ZONA / "web6"
(web6).mkdir(parents=True, exist_ok=True)
(web6 / "package.json").write_text("{}", encoding="utf-8")
check("server.js no frena", nc.estudio_pendiente(conv(), archivo(web6 / "server.js")) is None)
check("app.js en la raiz con package.json no frena", nc.estudio_pendiente(conv(), archivo(web6 / "app.js")) is None)
check("routes\\x.js no frena", nc.estudio_pendiente(conv(), archivo(web6 / "routes" / "x.js")) is None)
check("middleware\\x.js no frena", nc.estudio_pendiente(conv(), archivo(web6 / "middleware" / "x.js")) is None)
check("tests\\x.js no frena", nc.estudio_pendiente(conv(), archivo(web6 / "tests" / "x.js")) is None)
check("src/assets/x.js (front) SI frena", bool(nc.estudio_pendiente(conv(), archivo(web6 / "src" / "assets" / "x.js"))))
check("public/js/x.js (front) SI frena", bool(nc.estudio_pendiente(conv(), archivo(web6 / "public" / "js" / "x.js"))))
check("index.html sigue frenando", bool(nc.estudio_pendiente(conv(), archivo(web6 / "index.html"))))

# 'sin estudio' con negacion
web7 = ZONA / "web7"
a7 = archivo(web7 / "index.html")
for k, frase in enumerate(("no sin estudio, haz el estudio", "nada de sin estudio", "no lo hagas sin estudio")):
    check(f"'{frase}' NO libera (frena)", bool(nc.estudio_pendiente(conv(), archivo(ZONA / f"web7n{k}" / "index.html"), frase)))
    check(f"pide_sin_estudio('{frase}') es False", nc.pide_sin_estudio(frase) is False)
check("'sin estudio' pide", nc.pide_sin_estudio("sin estudio") is True)
check("'hazlo sin estudio' pide", nc.pide_sin_estudio("hazlo sin estudio") is True)
check("'no, hazlo sin estudio' pide", nc.pide_sin_estudio("no, hazlo sin estudio") is True)
web7b = ZONA / "web7b"
a7b = archivo(web7b / "index.html")
check("'no sin estudio' frena la 1.a vez", bool(nc.estudio_pendiente(conv(), a7b, "no sin estudio")))

# herencia por raiz: un subagente (otra conversacion) en la misma raiz
web8 = ZONA / "web8"
a8 = archivo(web8 / "index.html")
padre, hijo = conv(), conv()
check("la conversacion padre libera con 'sin estudio'", nc.estudio_pendiente(padre, a8, "sin estudio") is None)
check("el subagente (otra conversacion, misma raiz) hereda la liberacion", nc.estudio_pendiente(hijo, str(web8 / "css" / "x.css")) is None)
web9 = ZONA / "web9"
check("otra raiz NO hereda", bool(nc.estudio_pendiente(conv(), archivo(web9 / "index.html"))))
est = nc.leer_estado()
est["_raices"][str(web8).lower()]["hora"] = 1.0  # caducada (>12 h)
nc.guardar_estado(est)
check("la herencia caduca a las 12 h", bool(nc.estudio_pendiente(conv(), a8)))

# modos ticket / arreglo_urgente (nova_reales.modo_de falso)
import types  # noqa: E402

_previo = sys.modules.get("nova_reales")
falso = types.ModuleType("nova_reales")
MODOS_FALSOS = {}
falso.modo_de = lambda r: MODOS_FALSOS.get(Path(str(r)).name, "")
sys.modules["nova_reales"] = falso
try:
    web10 = ZONA / "web10"
    a10 = archivo(web10 / "index.html")
    MODOS_FALSOS["web10"] = "ticket"
    check("modo ticket no frena", nc.estudio_pendiente(conv(), a10) is None)
    MODOS_FALSOS["web10"] = "arreglo_urgente"
    check("modo arreglo_urgente no frena", nc.estudio_pendiente(conv(), a10) is None)
    MODOS_FALSOS["web10"] = "nuevo"
    check("modo nuevo SI frena", bool(nc.estudio_pendiente(conv(), a10)))
    MODOS_FALSOS["web10"] = ""
    check("modo desconocido SI frena", bool(nc.estudio_pendiente(conv(), a10)))
finally:
    if _previo is not None:
        sys.modules["nova_reales"] = _previo
    else:
        sys.modules.pop("nova_reales", None)

print(f"{sum(res)}/{len(res)}")
sys.exit(0 if all(res) else 1)
