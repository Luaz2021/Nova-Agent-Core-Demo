r"""
NOVA · COMPOSICION (28/11/2026, Claude). Lo que hace que dos webs NO sean la misma con otra piel.
Elige, con codigo y sin tokens:
  - el ARCO (orden de golpes: gancho, idea, producto, ambiente, carta, lugar, confianza, accion) segun lo que compra
    el cliente, sin repetir el orden de las ultimas webs (parecido por pares seguidos < 50 %);
  - el tipo de PORTADA segun la sensacion del ADN, sin repetir las 2 ultimas;
  - la VARIANTE de cada seccion cuidando el RITMO (nunca dos secciones pesadas seguidas) y los datos que hay.
Escribe <carpeta>/diseno/composicion.json; web.py la mete en datos._composicion y montar.py la obedece.
Uso: & $env:NOVA_PYTHON "<NOVA_HOME>\antigravity\herramientas\diseno\composicion.py" <carpeta> [--semilla N]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import carpeta_diseno, datos, escribir_json, leer_json, memoria  # noqa: E402


def _h(semilla, x) -> str:
    return hashlib.md5(f"{semilla}-{x}".encode()).hexdigest()


def parecido(a: list[str], b: list[str]) -> float:
    """Parecido de dos ordenes de secciones: pares seguidos en comun / pares totales (0 = nada, 1 = igual)."""
    pa, pb = set(zip(a, a[1:], strict=False)), set(zip(b, b[1:], strict=False))
    return len(pa & pb) / max(1, len(pa | pb))


def disponible(bloque: str, variante: str | None, d: dict) -> bool:
    fotos = len(d.get("fotos") or [])
    return {
        "manifiesto": bool(d.get("_manifiesto")), "cinta": bool(d.get("destacados")), "destacados": bool(d.get("destacados")),
        "galeria": fotos >= 5, "carta": bool(d.get("carta")), "visitanos": True, "horario": bool(d.get("horario")),
        "faq": bool(d.get("faq")), "resenas": bool(d.get("resenas")), "eventos": bool(d.get("eventos")),
        "reservar": bool((d.get("reservas") or {}).get("valor") or (d.get("negocio") or {}).get("telefono")),
    }.get(bloque, True) and not (bloque == "destacados" and variante == "zigzag" and fotos < 4)


def peso(cat: dict, bloque: str, variante: str | None) -> str:
    p = cat.get("peso", {})
    return p.get(f"{bloque}:{variante}") or p.get(bloque) or "medio"


def elegir(adn: dict, d: dict, proyecto: str, semilla: int) -> dict:
    cat = datos("composicion.json")
    mem = [m for m in memoria() if m.get("proyecto") != proyecto]
    compra = adn.get("que_compra", "producto")
    sens = adn.get("sensacion", "calido")
    # ---- portada
    usadas = [m.get("portada") for m in mem if m.get("portada")][-cat["reglas"]["no_repetir_portada_ultimas"]:]
    fotos = len(d.get("fotos") or [])
    posibles = [p for p in cat["portadas"].get(sens, ["foto"])
                if (p not in ("collage",) or fotos >= 2) and (p not in ("foto", "titular_sangre", "poster") or fotos >= 1)
                and (p != "video" or d.get("video")) and (p != "indice" or len(d.get("destacados") or []) >= 3)]
    posibles = sorted(posibles or ["tipografico"], key=lambda p: (p in usadas, _h(semilla, p)))
    portada = posibles[0]
    # ---- arco: el que menos se parece a las ultimas 3 webs
    plantilla = ["hero", "destacados", "carta", "reservar", "horario", "visitanos", "faq"]  # el orden de siempre: evitarlo
    ultimos = [m.get("orden") for m in mem if m.get("orden")][-3:] + [plantilla]
    mejor = None
    for arco in sorted(cat["arcos"].get(compra) or cat["arcos"]["producto"], key=lambda a: _h(semilla, json.dumps(a))):
        orden, variantes, previo = [], {"hero": portada}, "pesado"
        for golpe in arco:
            if golpe == "gancho":
                orden.append("hero")
                continue
            opciones = [o for o in cat["golpes"].get(golpe, []) if disponible(o[0], o[1], d) and o[0] not in orden]
            if golpe == "lugar":  # el lugar son dos piezas: visitanos + horario, en orden variable
                for b, v in sorted(opciones, key=lambda o: _h(semilla, o[0])):
                    orden.append(b)
                    variantes[b] = v
                previo = "medio"
                continue
            if golpe == "confianza":
                opciones = opciones[:1] + [o for o in opciones[1:] if o[0] == "resenas"]
            opciones = sorted(opciones, key=lambda o: (cat["reglas"]["no_dos_pesados_seguidos"] and previo == "pesado"
                                                        and peso(cat, *o) == "pesado", _h(semilla, f"{golpe}{o}")))
            for b, v in opciones[: (2 if golpe == "confianza" else 1)]:
                orden.append(b)
                variantes[b] = v
                previo = peso(cat, b, v)
        nota = max((parecido(orden, u) for u in ultimos), default=0)
        pz = [peso(cat, b, variantes.get(b)) for b in orden]
        castigo = 0.3 * sum(1 for x, y in zip(pz, pz[1:], strict=False) if x == y == "pesado")  # ritmo: nada de pesado+pesado
        if mejor is None or nota + castigo < mejor[0] + mejor[3]:
            mejor = (nota, orden, variantes, castigo)
    nota, orden, variantes, _ = mejor
    pesos = [peso(cat, b, variantes.get(b)) for b in orden]
    seguidos = sum(1 for a, b in zip(pesos, pesos[1:], strict=False) if a == b == "pesado")
    return {"portada": portada, "orden": orden, "variantes": variantes, "pesos": pesos,
            "parecido_max": round(nota, 2), "pesados_seguidos": seguidos,
            "aviso": "estructura demasiado parecida a una web reciente" if nota > cat["reglas"]["max_parecido_orden"] else ""}


def crear(carpeta: Path, d: dict, semilla: int | None = None) -> dict:
    carpeta = Path(carpeta).resolve()
    adn = leer_json(carpeta / "diseno" / "adn.json") or {}
    if semilla is None:
        semilla = int(hashlib.md5(carpeta.name.encode()).hexdigest(), 16) % 997
    comp = elegir(adn, d, carpeta.name, semilla)
    escribir_json(carpeta_diseno(carpeta) / "composicion.json", comp)
    return comp


def main() -> int:
    ap = argparse.ArgumentParser(description="Composicion de Nova: arco, portada, variantes y ritmo")
    ap.add_argument("carpeta")
    ap.add_argument("--semilla", type=int, default=None)
    a = ap.parse_args()
    carpeta = Path(a.carpeta).resolve()
    d = leer_json(carpeta / "datos_completos.json") or leer_json(carpeta / "datos.json") or {}
    c = crear(carpeta, d, a.semilla)
    variantes = c["variantes"]
    recorrido = " > ".join(f"{b}({variantes.get(b, '-')})" for b in c["orden"])
    print(f"[COMPOSICION] portada {c['portada']} · orden: {recorrido}")
    print(f"[COMPOSICION] parecido con webs recientes {c['parecido_max']} · pesados seguidos {c['pesados_seguidos']} {c['aviso']}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
