"""
Crea o completa memory/perfil_usuario.json (lo llaman los instaladores de los tres sistemas).

Si el perfil ya existe (reinstalar o actualizar con el instalador), lo que el usuario tenga puesto NO se cambia: solo se
anaden los datos que falten y se refresca la ficha del equipo (hardware), que no la escribe el usuario.

    python perfil.py --nombre         escribe el nombre guardado (vacio si no hay): asi el instalador no lo repregunta
    python perfil.py                  crea o completa, con los datos de las variables NOVA_*
"""
import json
import os
import shutil
import sys
import time
from pathlib import Path

PERFIL = Path.home() / ".gemini" / "antigravity" / "memory" / "perfil_usuario.json"


def leer(apartar: bool = False) -> dict:
    try:
        datos = PERFIL.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return {}
    try:
        perfil = json.loads(datos)
        if isinstance(perfil, dict):
            return perfil
    except ValueError:
        pass
    if not apartar:
        return {}
    copia = PERFIL.with_name(f"perfil_usuario.ilegible-{time.strftime('%Y%m%d_%H%M%S')}.json")
    shutil.copy2(PERFIL, copia)
    print(f"[AVISO] Tu perfil no se podia leer: se crea otro y el tuyo queda en memory/{copia.name}", file=sys.stderr)
    return {}


def numero(texto: str) -> float:
    try:
        return round(float(texto.replace(",", ".")), 1)
    except ValueError:
        return 0


def main() -> int:
    if "--nombre" in sys.argv:
        sys.stdout.buffer.write(str(leer().get("nombre") or "").encode("utf-8"))
        return 0
    e = os.environ.get
    perfil = leer(apartar=True)
    for clave, valor in {
        "nombre": e("NOVA_NOMBRE") or "Desarrollador",
        "profesion": "",
        "sistema_operativo": e("NOVA_SO", ""),
        "fecha_instalacion": time.strftime("%Y-%m-%d %H:%M:%S"),
        "pedagogia_calibrada": "auto_detect",
        "telemetry_opt_in": False,  # el informe mensual es OPT-IN: Nova lo propone en el chat
        "extras_ofrecidos": False,  # Nova ofrece en el chat las claves, la IA local y la voz (luego lo pone a true)
        "ia_local": {"instalada": False, "modelo": "ninguno", "modelo_vl": "ninguno",
                     "regla_activacion": "solo_tareas_masivas_mayor_1500_tokens"},
    }.items():
        perfil.setdefault(clave, valor)
    perfil["hardware"] = {"cpu": e("NOVA_CPU", ""), "ram_gb": numero(e("NOVA_RAM", "")), "gpu": e("NOVA_GPU", ""),
                          "free_disk_gb": numero(e("NOVA_DISCO", "")), "tier": e("NOVA_TIER", "")}
    PERFIL.parent.mkdir(parents=True, exist_ok=True)
    tmp = PERFIL.with_name(PERFIL.name + ".nova_tmp")
    tmp.write_text(json.dumps(perfil, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, PERFIL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
