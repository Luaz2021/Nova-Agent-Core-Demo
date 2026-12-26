r"""
NOVA · PUERTA UNICA DE WEBS (28/11/2026.
06/12/2026: TODO encargo de web (escritorio o movil, normal o premium) va al ESTUDIO DE DISENO (estudio_diseno.py, skill nova-diseno-estudio) con un
nivel normal|chill|top|premium escrito en idea.md; `nueva` ya NO monta moldes de la biblioteca por defecto: imprime el comando del estudio y sale con 4.
El montaje antiguo (moldes de la biblioteca o capitulos) solo existe con la bandera explicita `--molde biblioteca|capitulos` y avisa de que no es el camino.
Lo que sigue describe ese montaje antiguo (modo muestra: fotos del banco o generadas con IA y textos de ejemplo verosimiles):
  1. brief      (entrevista.py: preguntas con opciones, o --auto si el usuario dice "tu decides")
  2. ADN        (adn.py: paleta 60-30-10, 2 fuentes, estilo, foto, efecto firma; sin repetir webs anteriores)
  3. datos      (datos.json del cliente o MUESTRA escrita por Qwen en local; nunca resenas inventadas)
  4. medios     (generar.py kit: banco primero, IA solo lo que falte; todo se guarda para otras webs)
  5. montar     (almacen/biblioteca_web/montar.py con la direccion del ADN)
  6. juez       (detector_ia.py: 0 FALLAS o no se entrega) + memoria unica + CAMBIAR_ANTES_DE_PUBLICAR.md
Uso:
  <PYTHON> "<NOVA_HOME>/antigravity/herramientas/diseno/web.py" nueva <carpeta> "<pedido>" [--auto] [--nombre ".."]
        [--fotos-n 6] [--video] [--sin-ia] [--sin-detector] [--molde biblioteca|capitulos]     (sin --molde: va al estudio, rc 4)
  Molde (solo con la bandera): reloj / joya / coche de lujo (o --molde capitulos) -> plantilla "capitulos a sangre" (estilos/capitulos.py;
  el despiece con fotogramas sigue siendo a mano). --molde biblioteca -> biblioteca (montar.py).
Salida 0 = web lista y sin fallas · 1 = montada pero el detector ve fallas (leer diseno/detector_ia.md) · 3 = faltan las
respuestas de la entrevista (hazle las preguntas al usuario) · 2 = mal llamado · 4 = va al ESTUDIO DE DISENO (imprime el comando exacto;
siempre, salvo con --molde). Para el montaje antiguo, solo si el usuario lo pide expresamente: --molde biblioteca.
  web.py diseno <carpeta> "<pedido>"  -> estudio de diseno por pasos (estudio_diseno.py; skill nova-diseno-estudio).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.path.insert(1, str(AQUI / "estilos"))  # capitulos.py (molde premium de lujo)
from comun import AG, BIBLIOTECA, apuntar, carpeta_diseno, escribir_json, leer_json, modelos, normal  # noqa: E402

PROHIBIDAS = ["bienvenid", "siguiente nivel", "experiencia unica", "experiencia única", "calidad y confianza", "sin friccion",
              "sin fricción", "pasion por", "pasión por", "lleva tu", "eleva tu", "descubre"]


# ------------------------------------------------------------------------------------------------ 3. datos de muestra
def ciudad_de(pedido: str) -> str:
    m = re.search(r"\ben ([A-ZÁÉÍÓÚÑ][\wáéíóúñ]+(?:\s(?:de\s)?[A-ZÁÉÍÓÚÑ][\wáéíóúñ]+)?)", pedido)
    return m.group(1) if m else ""


def _slug(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", normal(t))[:20] or "tunegocio"


def contenido_qwen(brief: dict, ciudad: str) -> dict:
    """Destacados, carta, faq y horario de EJEMPLO, escritos por Qwen en local (0 tokens de nube)."""
    sys.path.insert(0, str(Path.home() / ".gemini" / "nova_core"))
    try:
        from ollama_comun import ensure_ollama_service, generar_qwen
    except ImportError:
        return {}
    if not ensure_ollama_service():
        return {}
    neg = brief.get("negocio") or {}
    prompt = (
        f"Negocio: {brief.get('pedido', '')}. Nombre: {neg.get('nombre', '')}. Ciudad: {ciudad or 'Espana'}.\n"
        "Escribe contenido de EJEMPLO verosimil para su web (luego el dueno pondra el real). Devuelve SOLO un JSON valido con:\n"
        '{"destacados": [4 objetos {"nombre", "etiqueta" (2-3 palabras), "descripcion" (1 frase, max 110 caracteres), "precio" (ej. "3,50 €" o "")}],\n'
        ' "carta": [2 o 3 objetos {"categoria", "items": [3 o 4 objetos {"nombre", "descripcion" (max 70 caracteres), "precio" (euros realistas de Espana, ej. "4,20 €")}]}],\n'
        '   (carta = LO QUE SE PAGA: en hosteleria la carta; en un servicio (gimnasio, clinica, taller, academia) las tarifas,\n'
        '    abonos o servicios con su precio, NUNCA productos de otra cosa),\n'
        ' "faq": [4 objetos {"p": pregunta real de un cliente antes de comprar o reservar, "r": respuesta general de 1-2 frases SIN inventar direcciones, telefonos ni datos concretos}],\n'
        ' "horario": [2 objetos {"dias": "Lunes a viernes", "dias_semana": [1,2,3,4,5], "abre": "HH:MM", "cierra": "HH:MM"}]}\n'
        "Espanol de Espana con tildes y ñ. Concreto y del oficio. PROHIBIDO: 'bienvenidos', 'siguiente nivel', 'experiencia unica', "
        "'calidad y confianza', 'pasion por', 'descubre', emojis. Solo el JSON."
    )
    try:
        texto, _ = generar_qwen(prompt, modelos().get("coder", "qwen3.5:9b"), num_predict=2200, temperatura=0.4)
        m = re.search(r"\{.*\}", texto, re.S)
        d = json.loads(m.group(0)) if m else {}
    except Exception:
        return {}
    limpio = json.dumps(d, ensure_ascii=False)
    if any(p in normal(limpio) for p in PROHIBIDAS):
        for p in PROHIBIDAS:
            limpio = re.sub(re.escape(p), "", limpio, flags=re.I)
        try:
            d = json.loads(limpio)
        except ValueError:
            pass
    return d if isinstance(d, dict) else {}


def limpiar_horario(datos: dict) -> None:
    """Qwen a veces pone 7 para el domingo u horas raras: 0=domingo ... 6=sabado, HH:MM."""
    horario = []
    for h in datos.get("horario") or []:
        if not isinstance(h, dict):
            continue
        dias = sorted({int(x) % 7 for x in (h.get("dias_semana") or []) if str(x).strip().lstrip("-").isdigit()})
        if dias and re.fullmatch(r"\d{1,2}:\d{2}", str(h.get("abre", ""))) and re.fullmatch(r"\d{1,2}:\d{2}", str(h.get("cierra", ""))):
            horario.append({**h, "dias_semana": dias})
    datos["horario"] = horario or [{"dias": "Lunes a viernes", "dias_semana": [1, 2, 3, 4, 5], "abre": "09:00", "cierra": "20:00"}]


CAMBIAR = ["Telefono, email, Instagram y direccion (son de ejemplo)", "Horario (de ejemplo)",
           "Productos / servicios destacados y sus precios (de ejemplo, escritos por Qwen)", "Carta o tarifas y precios (de ejemplo)",
           "Preguntas frecuentes (respuestas generales: revisalas)",
           "Fotos y video: son de MUESTRA (banco de Nova / generadas con IA / libres con credito): cambialas por las del negocio",
           "Resenas: no se ponen hasta que haya resenas REALES (Google, clientes)"]


def datos_muestra(carpeta: Path, brief: dict, con_qwen: bool = True) -> tuple[dict, list[str]]:
    """datos.json de la biblioteca rellenado como DEMO. Devuelve (datos, lista de lo que el cliente debe cambiar)."""
    plantilla = leer_json(BIBLIOTECA / "plantilla_datos.json", {}) or {}
    datos = json.loads(json.dumps(plantilla))
    datos.pop("_instrucciones", None)
    neg = brief.get("negocio") or {}
    ciudad = ciudad_de(brief.get("pedido", ""))
    nombre = neg.get("nombre") or "Tu negocio"
    slug = _slug(nombre)
    tel = "+34 600 000 000"
    datos["negocio"].update({"nombre": nombre, "tipo": brief.get("pedido", ""), "ciudad": ciudad, "direccion": f"Calle Mayor 1{', ' + ciudad if ciudad else ''}",
                             "telefono": tel, "email": f"hola@{slug}.es", "instagram": f"@{slug}", "notas": ""})
    datos["reservas"] = {"tipo": "telefono", "valor": tel}
    gen = contenido_qwen(brief, ciudad) if con_qwen else {}
    for clave in ("destacados", "carta", "faq", "horario"):
        if isinstance(gen.get(clave), list) and gen[clave]:
            datos[clave] = gen[clave]
    limpiar_horario(datos)
    if not gen:  # sin Qwen: lo minimo para que no queden huecos
        datos["horario"] = [{"dias": "Lunes a viernes", "dias_semana": [1, 2, 3, 4, 5], "abre": "09:00", "cierra": "20:00"},
                            {"dias": "Sábado", "dias_semana": [6], "abre": "10:00", "cierra": "14:00"}]
        datos["destacados"] = []
    datos["resenas"] = []  # NUNCA se inventan resenas (la seccion no sale hasta que haya reales)
    datos["estilo"] = {}
    datos["legal"] = {"pais": "ES", "titular": nombre}
    datos["_muestra"] = True  # datos de ejemplo: el cliente los cambia (CAMBIAR_ANTES_DE_PUBLICAR.md)
    return datos, list(CAMBIAR)


# ------------------------------------------------------------------------------------------------ cierre comun (detector, memoria, lista, mensajes)
def _detector(a, carpeta: Path, d: Path) -> dict:
    """Pasa detector_ia (perfil web) sobre el index.html y escribe diseno/detector_ia.md."""
    resultado = {"fallas": [], "avisos": []}
    if not a.sin_detector:
        import detector_ia as DET
        resultado = DET.revisar(str(carpeta / "index.html"), "web")
        (d / "detector_ia.md").write_text(DET.informe_md(resultado), encoding="utf-8")
        for x in resultado["fallas"]:
            print(f"[FALLA] {x['nombre']}: {x['donde']} -> {x['arreglo']}")
        for x in resultado["avisos"]:
            print(f"[AVISO] {x['nombre']}: {x['donde']}")
    return resultado


def _cerrar(carpeta: Path, d: Path, t0: float, resultado: dict, cambiar: list[str], fila: dict) -> int:
    """Memoria unica, CAMBIAR_ANTES_DE_PUBLICAR.md y mensajes finales. Devuelve el codigo de salida."""
    apuntar(fila)
    if cambiar:
        (carpeta / "CAMBIAR_ANTES_DE_PUBLICAR.md").write_text(
            "# Cambiar antes de publicar\n\nEsta web es una MUESTRA completa. Antes de publicarla, el cliente tiene que poner lo suyo:\n\n"
            + "\n".join(f"- [ ] {x}" for x in cambiar) + "\n\nDatos en `datos.json` (y fotos en `assets/`). Luego: web.py nueva <carpeta> otra vez.\n",
            encoding="utf-8")
    ok = not resultado["fallas"]
    print(f"[WEB] {'LISTA' if ok else 'MONTADA CON FALLAS'} en {time.time() - t0:.0f} s: {carpeta / 'index.html'}"
          + ("" if ok else f" · lee {d / 'detector_ia.md'} y arregla (o ajusta el ADN y repite)"))
    print("[WEB] Ensenale al usuario la web y la lista CAMBIAR_ANTES_DE_PUBLICAR.md. Revision con capturas: "
          f"<PYTHON> \"{AG / 'herramientas' / 'revision_visual' / 'revisar.py'}\" \"{carpeta}\"")
    return 0 if ok else 1


# ------------------------------------------------------------------------------------------------ molde capitulos (lujo)
SLOTS_FOTO = ["montado", "claro", "macro_1", "macro_2", "macro_3", "uso"]


def _ruta(x) -> str | None:
    """Ruta de una foto/video que puede venir como str o como dict {src: ..}."""
    if isinstance(x, dict):
        x = x.get("src")
    return str(x) if x else None


def montar_capitulos(a, carpeta: Path, d: Path, t0: float, brief: dict, adn: dict, datos: dict, ruta_datos: Path, tipo: str) -> int:
    """Rama 'capitulos': monta la plantilla premium (estilos/capitulos.py) con los textos del cliente o la muestra del tipo.
    NO pasa por concepto / composicion / juez de estructura: el arco de capitulos es fijo a proposito."""
    import capitulos as CAP

    escribir_json(ruta_datos, datos)  # guarda las fotos elegidas (como en la rama biblioteca)
    cambiar: list[str] = []  # (la lista de la biblioteca habla de carta y horario: aqui no aplica)
    marca = ((brief.get("negocio") or {}).get("nombre") or a.nombre or "").strip()
    muestra = bool(datos.get("_muestra"))
    c = datos.get("capitulos") if not muestra and isinstance(datos.get("capitulos"), dict) else None
    if c:
        c = dict(c)
        c["marca"] = c.get("marca") or marca or CAP.MUESTRAS[tipo]["marca"]
        print("[WEB] Textos de los capitulos: los del cliente (datos.json > capitulos)")
    else:
        c = json.loads(json.dumps(CAP.MUESTRAS[tipo]))
        if marca:
            c["marca"] = marca
        cambiar += ["Textos de los capítulos (de ejemplo): marca, producto, ficha de piezas, manifiesto y cierre",
                                   "Fotos de producto: montado (frente sobre negro), claro (sobre gris), 3 macros y en uso (son de muestra)"]
    fotos = [_ruta(f) for f in (datos.get("fotos") or [])]
    medios = {s: (fotos[i] if i < len(fotos) else None) for i, s in enumerate(SLOTS_FOTO)}
    medios["video"] = _ruta(datos.get("video"))
    fotogramas = CAP.contar_fotogramas(carpeta)
    if fotogramas == 0:
        cambiar.append("despiece: vídeo de Veo + ffmpeg en fotogramas/ (ver LEEME de la plantilla: kit_premium_3d/plantilla_capitulos_a_sangre)")
    avisos = CAP.montar(carpeta, c, medios, fotogramas, muestra)
    print(f"[WEB] Montada con molde capitulos (tipo {tipo}) · marca {c['marca']} · {fotogramas} fotogramas · "
          f"{'muestra' if muestra else 'datos del cliente'}")
    for x in avisos:
        print(f"[WEB] aviso: {x}")
    resultado = _detector(a, carpeta, d)
    return _cerrar(carpeta, d, t0, resultado, cambiar,
                   {"proyecto": carpeta.name, "puerta": "web.py", "molde": "capitulos", "categoria": f"lujo_{tipo}",
                    "sensacion": adn["sensacion"], "bg": adn["paleta"]["bg"], "accent": adn["paleta"]["accent"],
                    "display": adn["tipografia"]["display"], "texto": adn["tipografia"]["texto"],
                    "esqueleto": "-", "paleta": adn["paleta"].get("id")})  # sin portada/orden: no hay composicion (arco fijo)


# ------------------------------------------------------------------------------------------------ flujo
PIDE_ESTUDIO = re.compile(r"\b(premium|con efectos|muy vistosa|vistosa|tipo awwwards|awwwards|demo|practica|de prueba|"
                          r"que impacte|webgl|3d|cinematografica)\b")


def pide_estudio(pedido: str) -> bool:
    """05/12: pedidos que van al estudio de diseno y no a la biblioteca basica."""
    return bool(PIDE_ESTUDIO.search(normal(pedido or "")))


def nueva(a) -> int:
    import adn as ADN
    import entrevista as ENT

    carpeta = Path(a.carpeta).resolve()
    texto_pedido = a.pedido or (leer_json(carpeta / "diseno" / "brief.json", {}) or {}).get("pedido", "")
    if not a.molde:
        # 06/12 (Claude): puerta unica. Toda web va al estudio de diseno, con nivel; los moldes ya no son el camino por defecto.
        motivo = "premium, con efectos, demo o practica" if pide_estudio(texto_pedido) else "cualquier web"
        print(f"[WEB] Este encargo ({motivo}) NO se monta con moldes de la biblioteca: toda web, de escritorio o de móvil, va al ESTUDIO DE DISENO "
              "(skill nova-diseno-estudio) con un nivel normal|chill|top|premium (se escribe en idea.md; lee METODO_DISENADOR.md):")
        print(f'  <PYTHON> "{AQUI / "web.py"}" diseno "{carpeta}" "{texto_pedido}"')
        print("[WEB] (Montaje antiguo solo si el usuario lo pide expresamente: repite con --molde biblioteca o --molde capitulos.)")
        return 4
    print(f"[WEB] AVISO: montaje antiguo con --molde {a.molde}. Ya no es el camino: toda web va al estudio de diseno (web.py diseno). Sigo porque se pidio expresamente.")
    carpeta.mkdir(parents=True, exist_ok=True)
    d = carpeta_diseno(carpeta)
    t0 = time.time()
    # 1. brief
    if not (d / "brief.json").exists():
        if not a.auto:
            ENT.orden_preguntas(argparse.Namespace(carpeta=str(carpeta), pedido=a.pedido))
            print("[WEB] Faltan las respuestas: hazle las preguntas al usuario y luego entrevista.py responder ... "
                  "(o repite con --auto si dice 'tu decides').")
            return 3
        ENT.orden_auto(argparse.Namespace(carpeta=str(carpeta), pedido=a.pedido, nombre=a.nombre))
    brief = leer_json(d / "brief.json")
    if a.nombre and not (brief.get("negocio") or {}).get("nombre"):
        brief["negocio"]["nombre"] = a.nombre
        escribir_json(d / "brief.json", brief)
    # 2. ADN
    adn, _ = ADN.crear(carpeta)
    print(f"[WEB] ADN: {adn['sensacion_nombre']} · {adn['paleta']['bg']}/{adn['paleta']['accent']} · {adn['tipografia']['display']} + "
          f"{adn['tipografia']['texto']} · estilo {adn['estilo_biblioteca'] or 'auto'} · firma {adn['efecto_firma']['id']}")
    # molde: capitulos (lujo: reloj, joya, coche de lujo) o biblioteca (todo lo demas, flujo de siempre)
    import capitulos as CAP
    tipo = "" if a.molde == "biblioteca" else CAP.es_lujo(brief.get("pedido") or a.pedido)
    if a.molde == "capitulos" and not tipo:
        tipo = "reloj"
        print("[WEB] aviso: --molde capitulos pero el pedido no dice reloj, joya ni coche de lujo: uso la muestra 'reloj'")
    # 3. datos
    ruta_datos = carpeta / "datos.json"
    cambiar: list[str] = []
    if ruta_datos.exists():
        datos = leer_json(ruta_datos, {})
        if datos.get("_muestra"):
            limpiar_horario(datos)
            cambiar = list(CAMBIAR)
            print("[WEB] datos.json de MUESTRA (de una vuelta anterior): se reutiliza")
        else:
            print("[WEB] datos.json del cliente encontrado: se usan SUS datos")
    else:
        datos, cambiar = datos_muestra(carpeta, brief, con_qwen=not tipo)  # capitulos: no hace falta Qwen (carta, faq...)
        escribir_json(ruta_datos, datos)
        print(f"[WEB] Modo MUESTRA: datos de ejemplo en {ruta_datos} (lista de cambios en CAMBIAR_ANTES_DE_PUBLICAR.md)")
    # 4. medios
    propias = sorted(p for p in (carpeta / "assets").glob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")) \
        if (carpeta / "assets").exists() and brief.get("fotos") == "propias" else []
    if propias:
        datos["fotos"] = [{"src": f"assets/{p.name}", "alt": p.stem.replace("_", " ")} for p in propias]
    elif tipo and not datos.get("fotos"):
        # 03/12: el kit da planos genericos de negocio y el banco casa por palabras sueltas (salian helados en una
        # relojeria). Lujo necesita packshots del cliente: sin fotos propias la muestra sale sin imagenes y CAMBIAR las pide.
        print("[WEB] Molde capitulos: sin fotos propias no se usan fotos del banco ni del kit (hacen falta packshots del producto)")
    elif not datos.get("fotos"):
        import os

        import generar as GEN
        if a.sin_ia:  # solo lo que ya hay en el banco (0 creditos)
            os.environ["NOVA_GENERADOR"] = "ninguno"
        r = GEN.kit(carpeta, a.fotos_n, a.video and not a.sin_ia)
        if r["fotos"]:
            datos["fotos"] = [{"src": f["src"], "src_movil": f["src"], "alt": f["alt"]} for f in r["fotos"]]
            print(f"[WEB] Fotos: {len(r['fotos'])} ({r['nuevas']} generadas con IA y guardadas en el banco, {r['reusadas']} reutilizadas)")
        if r.get("video"):
            datos["video"] = r["video"]
    if tipo:  # molde capitulos (lujo): no necesita la biblioteca
        return montar_capitulos(a, carpeta, d, t0, brief, adn, datos, ruta_datos, tipo)
    sys.path.insert(0, str(BIBLIOTECA))
    import identidad
    import montar
    import textos
    cat = (brief.get("negocio") or {}).get("categoria") or ""
    rec = (brief.get("negocio") or {}).get("receta") or ""
    if not cat:
        cat, rec = montar.detectar_categoria(f"{brief.get('pedido', '')}")
    if not cat:
        cat = "profesionales"
        print("[WEB] aviso: no reconozco el tipo de negocio en la biblioteca: uso 'profesionales' (anadelo a categorias/)")
    if len(datos.get("fotos") or []) < 4:  # completar con fotos libres del tema (Openverse/Wikimedia, con credito)
        try:
            libres, _ = identidad.fotos(identidad.perfil(cat, rec, datos), 7 - len(datos.get("fotos") or []), 0)
            datos["fotos"] = (datos.get("fotos") or []) + libres
            print(f"[WEB] + {len(libres)} fotos libres del tema (con credito) para completar")
        except Exception as ex:
            print(f"[WEB] aviso: fotos libres no disponibles ({type(ex).__name__})")
    escribir_json(ruta_datos, datos)
    # 5. montar
    datos, generados, avisos_txt = textos.completar(datos)
    # 5b. concepto (idea, manifiesto, titulos propios) y composicion (arco, portada, variantes, ritmo)
    import composicion as COMP
    import concepto as CON
    con = leer_json(d / "concepto.json") if (d / "concepto.json").exists() and not a.nuevo_concepto else CON.crear(carpeta, datos)
    datos["_manifiesto"] = con.get("manifiesto") or ""
    datos["_titulos"] = {**(datos.get("_titulos") or {}), **(con.get("titulos") or {})}
    comp = COMP.crear(carpeta, datos)
    datos["_composicion"] = comp
    print(f"[WEB] Idea: {con.get('idea') or '-'} · publico {con.get('publico')}")
    print(f"[WEB] Composicion: portada {comp['portada']} · {' > '.join(comp['orden'])} · parecido con webs recientes {comp['parecido_max']}"
          + (f" · AVISO: {comp['aviso']}" if comp.get("aviso") else ""))
    escribir_json(carpeta / "datos_completos.json", datos)
    direccion = leer_json(d / "direccion_biblioteca.json", {})
    pagina, avisos_m, usados = montar.montar(datos, cat, rec, direccion, esqueleto=adn.get("estilo_biblioteca", ""))
    (carpeta / "index.html").write_text(pagina, encoding="utf-8")
    print(f"[WEB] Montada ({cat}/{rec or 'auto'}) con bloques: {', '.join(usados)}")
    for x in (avisos_txt + avisos_m)[:12]:
        print(f"[WEB] aviso: {x}")
    # 6. juez
    resultado = _detector(a, carpeta, d)
    # juez de ORIGINALIDAD de estructura (28/11): ni copia de una web reciente ni el orden de plantilla de siempre
    plantilla = ["hero", "destacados", "carta", "reservar", "horario", "visitanos", "faq"]
    if comp["parecido_max"] > 0.5:
        resultado["fallas"].append({"nombre": "Estructura repetida", "donde": f"parecido {comp['parecido_max']} con una web reciente",
                                    "arreglo": "repite con otra semilla o cambia la sensacion"})
        print(f"[FALLA] Estructura repetida: parecido {comp['parecido_max']} con una web reciente")
    if COMP.parecido(comp["orden"], plantilla) > 0.5:
        resultado["avisos"].append({"nombre": "Orden de plantilla", "donde": " > ".join(comp["orden"]), "arreglo": "otro arco"})
        print("[AVISO] El orden se parece al de plantilla de siempre")
    return _cerrar(carpeta, d, t0, resultado, cambiar,
                   {"proyecto": carpeta.name, "puerta": "web.py", "categoria": cat, "sensacion": adn["sensacion"], "bg": adn["paleta"]["bg"],
                    "accent": adn["paleta"]["accent"], "display": adn["tipografia"]["display"], "texto": adn["tipografia"]["texto"],
                    "esqueleto": adn.get("estilo_biblioteca", ""), "paleta": adn["paleta"].get("id"),
                    "portada": comp["portada"], "orden": comp["orden"]})


def main() -> int:
    ap = argparse.ArgumentParser(description="Puerta unica de webs de Nova (cerebro de diseno)")
    sub = ap.add_subparsers(dest="orden", required=True)
    p = sub.add_parser("nueva")
    p.add_argument("carpeta")
    p.add_argument("pedido", nargs="?", default="")
    p.add_argument("--auto", action="store_true", help="el usuario dice 'tu decides': Nova elige la sensacion")
    p.add_argument("--nombre", default="")
    p.add_argument("--fotos-n", type=int, default=6)
    p.add_argument("--video", action="store_true", help="video de portada (Pexels o movimiento lento local desde la foto)")
    p.add_argument("--sin-ia", action="store_true", help="no generar fotos (solo banco/biblioteca)")
    p.add_argument("--sin-detector", action="store_true")
    p.add_argument("--molde", choices=["biblioteca", "capitulos"], default=None,
                   help="montaje ANTIGUO con moldes (solo si el usuario lo pide): sin esta bandera `nueva` manda al estudio de diseno")
    p.add_argument("--nuevo-concepto", action="store_true", help="volver a escribir la idea y los titulos aunque ya existan")
    pd = sub.add_parser("diseno", help="estudio de diseno por pasos (equivale a estudio_diseno.py iniciar)")
    pd.add_argument("carpeta")
    pd.add_argument("pedido")
    a = ap.parse_args()
    if a.orden == "diseno":
        import estudio_diseno as ED
        return ED.main(["iniciar", a.carpeta, a.pedido])
    if a.orden == "nueva" and not a.pedido and not (Path(a.carpeta) / "diseno" / "brief.json").exists():
        print("[WEB] Falta el pedido: web.py nueva <carpeta> \"quiero una web para mi heladeria en Valencia\"")
        return 2
    return nueva(a)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
