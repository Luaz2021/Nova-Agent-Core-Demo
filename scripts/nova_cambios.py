"""Cambios de una sola vez: lo que una version nueva necesita mover, apartar o avisar en cada equipo (lista en nova_cambios.json).

Lo llama el Doctor al reparar. Lo aplicado se apunta en los datos locales de ESTE equipo (no se sincroniza): cada equipo hace los suyos.
Nunca borra ni pisa: apartar y lo que ya hubiera en el destino van a antigravity/backups/cambios/<id>.

    python nova_cambios.py             cuales faltan en este equipo (no aplica nada)
"""
from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_comun  # noqa: E402

LISTA = Path(__file__).resolve().with_name("nova_cambios.json")


def _hechos_f() -> Path:
    return nova_comun.datos_locales() / "cambios_aplicados.json"


def hechos() -> dict:
    try:
        d = json.loads(_hechos_f().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def pendientes() -> list[dict]:
    ya = hechos()
    return [c for c in json.loads(LISTA.read_text(encoding="utf-8"))["cambios"] if c["id"] not in ya]


def dentro(rel: str) -> Path:
    """Ruta dentro de ~/.gemini; nunca fuera ni la carpeta entera."""
    casa = nova_comun.NOVA_HOME.resolve()
    p = (casa / rel).resolve()
    if casa not in p.parents:
        raise ValueError(f"ruta fuera de Nova: {rel}")
    return p


def _apartar(p: Path, ident: str) -> None:
    destino = nova_comun.ANTIGRAVITY / "backups" / "cambios" / ident / p.relative_to(nova_comun.NOVA_HOME.resolve())
    if destino.exists():
        destino = destino.with_name(f"{destino.name}.{datetime.datetime.now():%H%M%S%f}")
    destino.parent.mkdir(parents=True, exist_ok=True)
    os.replace(p, destino)


def accion(a: dict, ident: str) -> str:
    """Hace una accion; devuelve el texto para el usuario, o ''. Repetirla no estropea nada."""
    tipo = a["tipo"]
    if tipo == "aviso":
        return a["texto"]
    if tipo == "comando_existe":
        return "" if shutil.which(a["nombre"]) else a["si_falta"]
    if tipo == "parar":
        import nova_lanzar
        nova_lanzar.parar(a["pieza"])
    elif tipo == "limpiar_estado":
        for f in map(dentro, a["archivos"]):
            if f.is_file():
                d = json.loads(f.read_text(encoding="utf-8"))
                limpio = {k: v for k, v in d.items() if a["contiene"] not in k}
                if limpio != d:
                    f.write_text(json.dumps(limpio, ensure_ascii=False), encoding="utf-8")
    elif tipo == "apartar":
        if (p := dentro(a["ruta"])).exists():
            _apartar(p, ident)
    elif tipo in ("mover", "copiar"):
        de, a_donde = dentro(a["de"]), dentro(a["a"])
        if de.exists() and not (tipo == "mover" and a_donde.exists()):  # mover: si ya esta, no se pisa
            a_donde.parent.mkdir(parents=True, exist_ok=True)
            if tipo == "mover":
                os.replace(de, a_donde)
            else:
                if a_donde.exists():
                    _apartar(a_donde, ident)
                (shutil.copytree if de.is_dir() else shutil.copy2)(de, a_donde)
    else:
        raise ValueError(f"tipo desconocido: {tipo}")
    return ""


def aplicar() -> tuple[list[str], list[str], list[str]]:
    """(ids aplicados, avisos para el usuario, fallos). Lo que falla queda pendiente."""
    listos, avisos, fallos = hechos(), [], []
    nuevos = []
    for c in pendientes():
        try:
            if not re.fullmatch(r"[\w.-]+", c["id"]) or set(c["id"]) == {"."}:
                raise ValueError("id no valido")
            textos = [t for a in c["acciones"] if (t := accion(a, c["id"]))]
        except Exception as e:  # noqa: BLE001  un cambio malo no para al Doctor ni a los demas
            fallos.append(f"{c['id']}: {e.__class__.__name__}: {e}")
            continue
        avisos += textos
        nuevos.append(c["id"])
        listos[c["id"]] = f"{datetime.datetime.now():%Y-%m-%d %H:%M}"
        _hechos_f().parent.mkdir(parents=True, exist_ok=True)
        _hechos_f().write_text(json.dumps(listos, ensure_ascii=False, indent=2), encoding="utf-8")
    return nuevos, avisos, fallos


def revisar(nota, reparar: bool) -> None:
    if not reparar:
        faltan = [c["id"] for c in pendientes()]
        nota("cambios", "AVISO" if faltan else "OK", f"por aplicar: {', '.join(faltan)} (repara: python nova_doctor.py --reparar)" if faltan else "nada pendiente")
        return
    nuevos, avisos, fallos = aplicar()
    nota("cambios", "ARREGLADO" if nuevos else "OK", f"aplicados: {', '.join(nuevos)}" if nuevos else "nada pendiente")
    for texto in avisos:
        nota("cambios", "AVISO", texto)
    for texto in fallos:
        nota("cambios", "AVISO", f"no se pudo aplicar entero, se reintenta: {texto}")


if __name__ == "__main__":
    print("\n".join(f"{c['id']}: {c['que']}" for c in pendientes()) or "Nada pendiente en este equipo.")
