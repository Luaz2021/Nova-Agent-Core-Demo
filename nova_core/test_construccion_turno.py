"""13/12/2026 (Claude): el encargo traducido con SECCION TECNICA activa el tema "construccion" de las lecturas
obligatorias (ESTANDAR_CONSTRUCCION.md); una web normal no. Estado de lecturas aislado en un temporal."""

import os
import sys
import tempfile
from pathlib import Path

os.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent))

import nova_hook_turno as h  # noqa: E402
import nova_lecturas as L  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="constr_turno_"))
if hasattr(L, "ESTADO"):
    L.ESTADO = tmp / "estado_lecturas.json"

total = ok = 0


def check(nombre: str, cond: bool) -> None:
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "FALLO ") + nombre)


def temas(conv: str, msg: str) -> list:
    h.pre({"conversationId": conv, "invocationNum": 0, "lastUserInput": msg, "workspacePaths": []})
    return L._leer_estado().get("lecturas:" + conv, {}).get("temas") or []


t1 = temas("prueba-ct-panel", "hazme un panel administrativo en flet para gestionar pedidos")
check("panel Flet de pedidos activa el tema construccion", "construccion" in t1)
check("panel Flet de pedidos activa el tema paneles", "paneles" in t1)
check("panel Flet de pedidos NO activa flow", "flow" not in t1)
t2 = temas("prueba-ct-api", "hazme una API para gestionar reservas")
check("API de reservas activa construccion", "construccion" in t2)
check("API de reservas NO activa paneles", "paneles" not in t2)
t3 = temas("prueba-ct-web", "hazme una web premium para un cortador de jamon")
check("web normal NO activa construccion", "construccion" not in t3)
check("web normal NO activa paneles", "paneles" not in t3)
t4 = temas("prueba-ct-charla", "que es una API?")
check("charla NO activa construccion", "construccion" not in t4)
guias = L.guias_pendientes({"temas": ["construccion"], "leidas": {}}, ["construccion"]) if hasattr(L, "guias_pendientes") else []
check("la guia del tema es ESTANDAR_CONSTRUCCION.md y existe",
      any(Path(g).name == "ESTANDAR_CONSTRUCCION.md" and Path(g).is_file() for g in guias))
guias_p = L.guias_pendientes({"temas": ["paneles"], "leidas": {}}, ["paneles"]) if hasattr(L, "guias_pendientes") else []
check("la guia del tema paneles es GUIA_PANELES.md y existe",
      any(Path(g).name == "GUIA_PANELES.md" and Path(g).is_file() for g in guias_p))

print(f"{ok}/{total}")
sys.exit(0 if ok == total else 1)
