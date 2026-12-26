"""15/12 (Claude, OK del usuario): candidatas a freno de codigo de nova_aprendido.py.
Una regla activa con 3+ veces es candidata solo si su campo `freno` esta vacio; con texto (donde vive el freno, "parcial: ..."
o "no: criterio/visual ...") ya esta decidida. No lee ni escribe el aprendido.jsonl real.
Ejecutar: python test_nova_aprendido.py   (codigo 0 si todo OK)"""
import importlib.util
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("nova_aprendido_t", str(AQUI / "nova_aprendido.py"))
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)


def r(id_, veces=3, estado="activa", freno=None):
    d = {"id": id_, "veces": veces, "estado": estado}
    if freno is not None:
        d["freno"] = freno
    return d


reglas = [r("a"), r("b", freno=""), r("c", freno="  "), r("d", freno="no: criterio/visual (el usuario 15/12)"),
          r("e", freno="parcial: qa.py paso_jdbc"), r("f", veces=2), r("g", estado="en_codigo"), r("h", veces=7)]
cand = A.candidatas(reglas)
casos = [
    ("sin campo freno y 3+ veces -> candidata", "a" in cand and "h" in cand),
    ("freno vacio o solo espacios -> candidata", "b" in cand and "c" in cand),
    ("freno 'no: criterio/visual' -> ya decidida", "d" not in cand),
    ("freno 'parcial: ...' -> ya decidida", "e" not in cand),
    ("menos de 3 veces o en_codigo -> nunca", "f" not in cand and "g" not in cand),
    ("el orden del dataset se respeta", cand == ["a", "b", "c", "h"]),
]
ok = 0
for nombre, cond in casos:
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre)
print(f"\n{ok}/{len(casos)}")
sys.exit(0 if ok == len(casos) else 1)
