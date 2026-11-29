r"""
NOVA · ENTREVISTA DE DISENO (28/11/2026, Claude).
Para usuarios que NO saben de diseno ("quiero una web bonita"): 5 preguntas con OPCIONES, nunca abiertas del tipo
"que estilo quieres". Con las respuestas escribe <carpeta>/diseno/brief.json (las 5 lineas de un brief de verdad).
  preguntas <carpeta> "<pedido>"            -> diseno/entrevista.json + imprime las preguntas para hacerselas al usuario
  responder <carpeta> --nombre .. --sensacion 2 [--colores "#hex,#hex"] [--fotos muestra|propias] [--compra producto]
            [--web-que-gusta URL] [--publico ".."] [--notas ".."]   -> diseno/brief.json
  auto      <carpeta> "<pedido>" [--nombre ..]  -> brief.json eligiendo Nova (cuando el usuario dice "tu decides")
Uso: & $env:NOVA_PYTHON "<NOVA_HOME>\antigravity\herramientas\diseno\entrevista.py" <orden> ...
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import BIBLIOTECA, carpeta_diseno, datos, escribir_json, hex_rgb, leer_json, memoria, normal  # noqa: E402

COMPRA = {
    "producto": "lo que vendes, de cerca y apetecible (pan, cafe, helado, ropa de autor...)",
    "espacio": "el sitio y su equipamiento (gimnasio, coworking, estudio, taller)",
    "experiencia": "como se va a sentir el cliente (hotel, restaurante, evento, spa)",
    "confianza": "quien atiende y su trayectoria (clinica, abogado, academia, asesoria)",
    "catalogo": "elegir y comprar entre muchos productos (tienda online)",
}
COMPRA_POR_TIPO = [
    (r"gimnas|crossfit|box|coworking|estudio|taller|padel|escalad|pilates|yoga", "espacio"),
    (r"hotel|casa rural|restaur|spa|evento|boda|bar\b|discoteca|bodega", "experiencia"),
    (r"clinic|fisio|psicol|dentist|abogad|asesor|academ|veterin|nutric|optic|seguro", "confianza"),
    (r"tienda online|ecommerce|e-commerce|catalogo", "catalogo"),
]


def detectar(pedido: str) -> dict:
    """Categoria y receta de la biblioteca + palabra de tipo para las sensaciones."""
    cat, rec = "", ""
    try:
        sys.path.insert(0, str(BIBLIOTECA))
        import montar
        cat, rec = montar.detectar_categoria(pedido)
    except Exception:
        pass
    return {"categoria": cat or "", "receta": rec or "", "texto": normal(pedido)}


def sensaciones_ordenadas(texto: str) -> list[tuple[str, dict, int]]:
    sens = datos("sensaciones.json").get("sensaciones", {})
    res = []
    for k, s in sens.items():
        puntos = sum(2 for a in s.get("afines", []) if re.search(r"\b" + re.escape(normal(a)) + r"(s|es)?\b", texto))  # "bar" no es "barrio"
        res.append((k, s, puntos))
    return sorted(res, key=lambda x: -x[2])


def compra_por_tipo(texto: str) -> str:
    for patron, compra in COMPRA_POR_TIPO:
        if re.search(patron, texto):
            return compra
    return "producto"


def orden_preguntas(a) -> int:
    carpeta = Path(a.carpeta).resolve()
    d = carpeta_diseno(carpeta)
    det = detectar(a.pedido)
    orden = sensaciones_ordenadas(det["texto"])
    preguntas = {
        "pedido": a.pedido, "categoria": det["categoria"], "receta": det["receta"],
        "sensaciones": [{"n": i + 1, "id": k, "nombre": s["nombre"], "para_usuario": s["para_usuario"], "recomendada": p > 0}
                        for i, (k, s, p) in enumerate(orden)],
        "compra_sugerida": compra_por_tipo(det["texto"]),
    }
    escribir_json(d / "entrevista.json", preguntas)
    print("[ENTREVISTA] Hazle al usuario ESTAS preguntas (todas juntas, cortas, con las opciones numeradas). Si dice")
    print("             'tu decides' o no sabe, usa: entrevista.py auto <carpeta> \"<pedido>\"")
    print("1) ¿Como se llama el negocio y que vendes o haces? (una frase)")
    print("2) ¿Que sensacion quieres que de la web? Elige un numero:")
    for s in preguntas["sensaciones"]:
        print(f"   {s['n']}. {s['nombre']}{'  (recomendada)' if s['recomendada'] else ''}: {s['para_usuario']}")
    print("3) ¿Tienes colores o logo de la marca?  a) Si (dime los colores o sube el logo)  b) No, proponmelos tu")
    print("4) ¿Tienes fotos o videos tuyos?  a) Si (subelos)  b) No: pon fotos de muestra profesionales y luego pongo las mias")
    print("5) Nada mas entrar, ¿que tiene que ver tu cliente?")
    for k, v in COMPRA.items():
        print(f"   - {k}: {v}{'  (sugerido)' if k == preguntas['compra_sugerida'] else ''}")
    print("6) (opcional) ¿Hay alguna web que te guste? Pega el enlace.")
    print(f"[ENTREVISTA] Con las respuestas: entrevista.py responder \"{carpeta}\" --nombre \"..\" --sensacion N "
          "[--colores \"#hex,#hex\"] [--fotos muestra|propias] [--compra ..] [--web-que-gusta URL]")
    return 0


def construir_brief(carpeta: Path, pedido: str, nombre: str, sensacion: str, colores: list[str], fotos: str, compra: str,
                    refs: list[str], publico: str, notas: str, origen: str) -> dict:
    sens = datos("sensaciones.json").get("sensaciones", {})
    det = detectar(f"{pedido} {nombre}")
    s = sens.get(sensacion, {})
    brief = {
        "pedido": pedido, "origen": origen,
        "negocio": {"nombre": nombre, "categoria": det["categoria"], "receta": det["receta"], "publico": publico, "notas": notas},
        "sensacion": sensacion, "transmite": s.get("para_usuario", ""),
        "colores_cliente": colores,
        "fotos": fotos,  # propias | muestra
        "que_compra": compra,
        "referencias": [{"url": u, "que_gusta": ""} for u in refs],
        "modo": "muestra" if fotos != "propias" else "real",
        "brief_5_lineas": [
            f"Marca: {nombre or '(sin nombre)'} — {pedido}",
            f"Tiene que transmitir: {s.get('nombre', sensacion)} ({s.get('para_usuario', '')})",
            f"Colores: {', '.join(colores) if colores else 'los propone Nova (adn.py), 60-30-10'}",
            "Tipografia: la elige adn.py entre las de la sensacion, sin repetir la de webs anteriores",
            f"Referencias: {', '.join(refs) if refs else 'las de la biblioteca y referencias.py'}",
        ],
    }
    escribir_json(carpeta_diseno(carpeta) / "brief.json", brief)
    return brief


def _sensacion(valor: str, carpeta: Path, pedido: str) -> str:
    sens = datos("sensaciones.json").get("sensaciones", {})
    v = str(valor or "").strip().lower()
    if v in sens:
        return v
    if v.isdigit():
        ent = leer_json(carpeta / "diseno" / "entrevista.json", {}) or {}
        lista = ent.get("sensaciones") or [{"id": k} for k, _, _ in sensaciones_ordenadas(normal(pedido))]
        i = int(v) - 1
        if 0 <= i < len(lista):
            return lista[i]["id"]
    for k, s in sens.items():
        if v and v in normal(s["nombre"]):
            return k
    return ""


def orden_responder(a) -> int:
    carpeta = Path(a.carpeta).resolve()
    ent = leer_json(carpeta / "diseno" / "entrevista.json", {}) or {}
    pedido = a.pedido or ent.get("pedido", "")
    sensacion = _sensacion(a.sensacion, carpeta, pedido)
    if not sensacion:
        print("[ENTREVISTA] --sensacion: numero de la lista o id (calido, elegante, energico, tranquilo, tecnico, divertido)")
        return 2
    colores = [c.strip() if c.strip().startswith("#") else "#" + c.strip() for c in re.split(r"[,\s]+", a.colores or "") if c.strip()]
    colores = [c.upper() for c in colores if hex_rgb(c)]
    compra = a.compra if a.compra in COMPRA else (ent.get("compra_sugerida") or compra_por_tipo(normal(pedido)))
    b = construir_brief(carpeta, pedido, a.nombre, sensacion, colores, "propias" if a.fotos.startswith("prop") else "muestra",
                        compra, [u for u in a.web_que_gusta if u], a.publico, a.notas, "usuario")
    print(f"[ENTREVISTA] brief.json listo: {carpeta / 'diseno' / 'brief.json'}")
    for linea in b["brief_5_lineas"]:
        print(f"   - {linea}")
    print(f"[ENTREVISTA] Siguiente: web.py nueva \"{carpeta}\"  (o adn.py \"{carpeta}\" si vas por el estudio)")
    return 0


def orden_auto(a) -> int:
    carpeta = Path(a.carpeta).resolve()
    texto = normal(f"{a.pedido} {a.nombre}")
    orden = sensaciones_ordenadas(texto)
    det = detectar(a.pedido)
    usadas = [m.get("sensacion") for m in memoria() if m.get("categoria") == det["categoria"] and m.get("sensacion")][-2:]
    candidatas = [k for k, _, p in orden if p > 0] or [k for k, _, _ in orden[:2]]
    elegida = next((k for k in candidatas if k not in usadas), candidatas[0])
    b = construir_brief(carpeta, a.pedido, a.nombre, elegida, [], "muestra", compra_por_tipo(texto), [], "", "", "auto (Nova decide)")
    print(f"[ENTREVISTA] Nova decide: sensacion '{elegida}' ({b['transmite']}), ensena '{b['que_compra']}'"
          + (f"; evitadas por ser las ultimas de {det['categoria']}: {', '.join(usadas)}" if usadas else ""))
    print(f"[ENTREVISTA] brief.json: {carpeta / 'diseno' / 'brief.json'}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Entrevista de diseno de Nova (usuarios que no saben de diseno)")
    sub = ap.add_subparsers(dest="orden", required=True)
    p = sub.add_parser("preguntas")
    p.add_argument("carpeta")
    p.add_argument("pedido")
    p = sub.add_parser("responder")
    p.add_argument("carpeta")
    p.add_argument("--pedido", default="")
    p.add_argument("--nombre", default="")
    p.add_argument("--sensacion", required=True)
    p.add_argument("--colores", default="")
    p.add_argument("--fotos", default="muestra")
    p.add_argument("--compra", default="")
    p.add_argument("--web-que-gusta", action="append", default=[])
    p.add_argument("--publico", default="")
    p.add_argument("--notas", default="")
    p = sub.add_parser("auto")
    p.add_argument("carpeta")
    p.add_argument("pedido")
    p.add_argument("--nombre", default="")
    a = ap.parse_args()
    return {"preguntas": orden_preguntas, "responder": orden_responder, "auto": orden_auto}[a.orden](a)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
