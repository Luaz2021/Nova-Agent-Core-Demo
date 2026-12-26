"""06/12 (Claude, OK del usuario): texto del freno de webs de mas de 400 lineas.
- Dentro de un proyecto que ya usa el estudio (<proyecto>/diseno/estado_estudio.json) solo pide partir el archivo.
- Fuera del estudio sigue explicando como empezar con el ESTUDIO DE DISENO.
- El limite no se afloja: en los dos casos es "deny".
Uso: <PYTHON> test_hook_texto_400.py  (codigo 0 si todo OK)."""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"  # 13/12: las pruebas no ensucian telemetria_hooks.jsonl
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_hook as h  # noqa: E402

fallos = []


def comprueba(nombre, cond, extra=""):
    print(("OK " if cond else "MAL"), nombre, "" if cond else extra)
    if not cond:
        fallos.append(nombre)


raiz = Path(tempfile.mkdtemp(prefix="t_400_")) / "zona_pruebas"
con = raiz / "con_estudio"
sin = raiz / "sin_estudio"
(con / "diseno").mkdir(parents=True)
(con / "diseno" / "estado_estudio.json").write_text(json.dumps({"pasos": {}}), encoding="utf-8")
(con / "css").mkdir()
sin.mkdir(parents=True)
grande = "\n".join(f"p.c{i} {{ color: red; }}" for i in range(h.MAX_LINEAS_NUBE + 50))

comprueba("proyecto_en_estudio detecta el estudio (archivo en subcarpeta)", h.proyecto_en_estudio(con / "css" / "a.css"))
comprueba("proyecto_en_estudio: sin estado_estudio.json es False", not h.proyecto_en_estudio(sin / "a.css"))

d1, m1 = h.regla_contenido("write_to_file", {"TargetFile": str(con / "css" / "estilos.css"), "CodeContent": grande}, "t400-a", "encargo")
comprueba("dentro del estudio: sigue bloqueado", d1 == "deny", f"{d1} {m1[:120]}")
comprueba("dentro del estudio: pide partir el archivo", "Parte el archivo" in m1 and str(h.MAX_LINEAS_NUBE) in m1, m1[:200])
comprueba("dentro del estudio: no repite como empezar el estudio", "ESTUDIO DE DISENO" not in m1 and "diseno \"<carpeta>\"" not in m1, m1[:200])

d2, m2 = h.regla_contenido("write_to_file", {"TargetFile": str(sin / "estilos.css"), "CodeContent": grande}, "t400-b", "encargo")
comprueba("fuera del estudio: sigue bloqueado", d2 == "deny", f"{d2} {m2[:120]}")
comprueba("fuera del estudio: explica el ESTUDIO DE DISENO", "ESTUDIO DE DISENO" in m2, m2[:200])

pequeno = "\n".join("p{}" for _ in range(20))
d3, _ = h.regla_contenido("write_to_file", {"TargetFile": str(con / "css" / "b.css"), "CodeContent": pequeno}, "t400-c", "encargo")
comprueba("archivo pequeno dentro del estudio no se frena por lineas", d3 != "deny")

print("\n" + ("TODO OK" if not fallos else f"{len(fallos)} FALLOS: {fallos}"))
sys.exit(1 if fallos else 0)
