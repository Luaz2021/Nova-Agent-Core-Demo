r"""
NOVA · CONCEPTO (28/11/2026, Claude). La capa que faltaba: la IDEA que hace que una web sea ESA web.
Con el brief y los datos del negocio, Qwen (en local, 0 tokens de nube) escribe:
  - idea: una frase que solo vale para este negocio (no un eslogan generico);
  - publico: barrio | joven | familia | premium | profesional, y que le importa;
  - manifiesto: 1-2 frases grandes para la seccion "idea" (respiro entre secciones pesadas);
  - titulos propios de cada seccion (adios a "Te guardamos sitio" en todas las webs).
Filtra las frases de plantilla de reglas.json. Escribe <carpeta>/diseno/concepto.json.
Uso: & $env:NOVA_PYTHON "<NOVA_HOME>\antigravity\herramientas\diseno\concepto.py" <carpeta>
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import carpeta_diseno, datos, escribir_json, leer_json, modelos, normal  # noqa: E402

PUBLICOS = ("barrio", "joven", "familia", "premium", "profesional")
TITULOS = ("destacados", "carta", "galeria", "reservar", "horario", "visitanos", "faq")
MAX = {"idea": 140, "manifiesto": 190, "titulo": 48}


def limpio(t: str, prohibidas: list[str]) -> str:
    t = re.sub(r"\s+", " ", str(t or "")).strip().strip('"«»')
    return "" if any(p in normal(t) for p in prohibidas) else t


def generar(brief: dict, d: dict, adn: dict) -> dict:
    sys.path.insert(0, str(Path.home() / ".gemini" / "nova_core"))
    try:
        from ollama_comun import ensure_ollama_service, generar_qwen
    except ImportError:
        return {}
    if not ensure_ollama_service():
        return {}
    neg = d.get("negocio") or {}
    productos = ", ".join(x.get("nombre", "") for x in (d.get("destacados") or [])[:5])
    carta = "; ".join(f"{c.get('categoria', '')}: " + ", ".join(i.get("nombre", "") for i in (c.get("items") or [])[:3])
                      for c in (d.get("carta") or [])[:3])
    secciones = (  # que hay DE VERDAD en cada seccion: el titulo tiene que describirlo (antes salian titulos sin relacion)
        f"destacados = los productos o servicios estrella ({productos or 'sin lista'}); "
        f"carta = la lista de precios ({carta or 'sin lista'}); galeria = fotos del local y del ambiente; "
        "reservar = boton para llamar o reservar; horario = dias y horas de apertura; visitanos = direccion, mapa y contacto; "
        "faq = preguntas frecuentes de clientes.")
    prompt = (
        f"Negocio: {brief.get('pedido', '')}. Nombre: {neg.get('nombre', '')}. Ciudad: {neg.get('ciudad', '')}.\n"
        f"Productos o servicios: {productos or '(sin lista)'}. Sensacion buscada: {adn.get('sensacion_nombre', '')}. "
        f"Lo que el cliente compra de verdad: {adn.get('que_compra', '')}.\n"
        "Eres director creativo de una agencia premiada. Escribe la IDEA de su web. Devuelve SOLO este JSON:\n"
        '{"idea": "una frase (max 120 caracteres) que SOLO valga para este negocio: un angulo concreto, no un eslogan",\n'
        ' "publico": "barrio | joven | familia | premium | profesional",\n'
        ' "que_le_importa": "lo que ese publico mira antes de decidir, en 1 frase",\n'
        ' "manifiesto": "1 o 2 frases (max 170 caracteres) para leer en grande; concretas, con algo del oficio o del lugar",\n'
        ' "titulos": {"destacados": "", "carta": "", "galeria": "", "reservar": "", "horario": "", "visitanos": "", "faq": ""}}\n'
        f"Lo que hay en cada seccion: {secciones}\n"
        "Los titulos: de 2 a 6 palabras, propios de ESTE negocio, y cada uno DESCRIBE lo que hay en su seccion (si la carta "
        "son tarifas, el titulo habla de tarifas; la de visitanos, de como llegar). Con caracter si encaja (ej. para una "
        "heladeria: 'Sabores de esta semana', 'Ven antes de que se acabe'). Espanol de Espana con tildes. PROHIBIDO: 'bienvenidos', "
        "'experiencia unica', 'calidad', 'pasion', 'descubre', 'siguiente nivel', 'tu mejor', emojis, signos de exclamacion."
    )
    try:
        texto, _ = generar_qwen(prompt, modelos().get("coder", "qwen3.5:9b"), num_predict=700, temperatura=0.6)
        m = re.search(r"\{.*\}", texto, re.S)
        return json.loads(m.group(0)) if m else {}
    except Exception:
        return {}


def crear(carpeta: Path, d: dict) -> dict:
    carpeta = Path(carpeta).resolve()
    brief = leer_json(carpeta / "diseno" / "brief.json") or {}
    adn = leer_json(carpeta / "diseno" / "adn.json") or {}
    prohibidas = [normal(p) for p in datos("reglas.json").get("frases_ia", [])] + ["calidad", "pasion", "descubre", "tu mejor", "!"]
    g = generar(brief, d, adn)
    titulos = {}
    for k in TITULOS:
        t = limpio((g.get("titulos") or {}).get(k, ""), prohibidas)
        if t and len(t) <= MAX["titulo"]:
            titulos[k] = t[0].upper() + t[1:]
    publico = str(g.get("publico", "")).strip().lower()
    c = {
        "idea": limpio(g.get("idea", ""), prohibidas)[: MAX["idea"]],
        "publico": publico if publico in PUBLICOS else "barrio",
        "que_le_importa": limpio(g.get("que_le_importa", ""), prohibidas)[:160],
        "manifiesto": limpio(g.get("manifiesto", ""), prohibidas)[: MAX["manifiesto"]],
        "titulos": titulos,
        "origen": "Qwen local" if g else "sin Qwen (titulos genericos)",
    }
    escribir_json(carpeta_diseno(carpeta) / "concepto.json", c)
    return c


def main() -> int:
    ap = argparse.ArgumentParser(description="Concepto de Nova: idea, publico, manifiesto y titulos propios")
    ap.add_argument("carpeta")
    a = ap.parse_args()
    carpeta = Path(a.carpeta).resolve()
    d = leer_json(carpeta / "datos_completos.json") or leer_json(carpeta / "datos.json") or {}
    c = crear(carpeta, d)
    print(f"[CONCEPTO] idea: {c['idea'] or '-'}\n[CONCEPTO] publico: {c['publico']} · manifiesto: {c['manifiesto'] or '-'}")
    print("[CONCEPTO] titulos: " + " · ".join(f"{k}: {v}" for k, v in c["titulos"].items()))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
