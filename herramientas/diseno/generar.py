r"""
NOVA · BANCO DE MEDIOS + GENERADOR CON IA (28/11/2026; permiso del usuario para gastar creditos).
Fotos (y videos) PROFESIONALES de muestra para que cada web salga 100 % hecha. Despues el cliente pone las suyas.
TODO lo que se genera se GUARDA en el banco de medios (herramientas/diseno/datos/banco_medios, o NOVA_TRABAJO/banco_medios) con etiquetas, y ANTES de generar se
busca en el banco: lo ya pagado se reutiliza en otras webs.
  buscar "<consulta>" [--tipo foto|video]                 -> lo que ya hay en el banco
  foto   <carpeta> --que "<lo que se ve>" [--nombre hero] [--ratio 16:9] [--calidad alta] [--nuevo] [--desde img]
  video  <carpeta> --que "<lo que se ve>" [--desde assets/hero.webp] [--segundos 6]
  kit    <carpeta> [--n 6] [--video]                      -> juego completo de fotos (y video) segun brief + ADN
  lista                                                    -> resumen del banco
Fotos: Gemini (gemini-3.1-flash-image; con --calidad alta gemini-3-pro-image) con la clave del cofre (GOOGLE_API_KEY /
GEMINI_API_KEY). Videos: Pexels si hay PEXELS_API_KEY; si no, video LOCAL con FFmpeg desde una foto (movimiento lento
de camara, 0 creditos). Nunca imprime claves.
Uso: <PYTHON> "<NOVA_HOME>/antigravity/herramientas/diseno/generar.py" <orden> ...
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import BANCO, carpeta_diseno, escribir_json, leer_json, normal  # noqa: E402

sys.path.insert(0, str(Path.home() / ".gemini" / "antigravity" / "scripts"))
import nova_claves  # noqa: E402

INDICE = BANCO / "indice.json"
MODELO_FOTO = os.environ.get("NOVA_MODELO_FOTO", "gemini-3.1-flash-image")
MODELO_FOTO_ALTA = os.environ.get("NOVA_MODELO_FOTO_ALTA", "gemini-3-pro-image")
VACIAS = {"de", "la", "el", "los", "las", "y", "en", "con", "un", "una", "para", "del", "a", "al", "por", "the", "of", "and",
          "with", "in", "on", "for", "sobre", "que", "se", "su", "sus"}
CIERRE_PROMPT = ("Professional commercial photograph for a small business website, shot on a full-frame camera with a prime lens, "
                 "believable real-world details and imperfections, natural color grading. No text, no letters, no signs with words, "
                 "no logos, no watermark, no brand names, no frames or borders.")
SIN_VENTANA = 0x08000000 if os.name == "nt" else 0

# lo que hace falta ensenar segun lo que compra el cliente (kit)
PLANOS = {
    "producto": ["hero: el producto estrella muy de cerca, apetecible, con aire arriba para un titular", "el producto en las manos de quien lo hace",
                 "varios productos de la carta vistos desde arriba sobre la mesa del local", "detalle de textura del producto (macro)",
                 "el mostrador o vitrina del local con producto", "un cliente disfrutando el producto, sin mirar a camara", "el interior del local con luz bonita"],
    "espacio": ["hero: el espacio principal amplio con su equipamiento, con aire arriba para un titular", "una persona usando el equipamiento, accion real",
                "detalle del material o la herramienta mas caracteristica", "otra zona del espacio", "el equipo de trabajo en accion, sin posar",
                "la entrada o fachada del local", "un detalle de ambiente (luz, textura, orden)"],
    "experiencia": ["hero: el ambiente del lugar en su mejor momento, con aire arriba para un titular", "detalle de la mesa o la habitacion preparada",
                    "personas disfrutando, naturales, sin mirar a camara", "el plato o servicio estrella", "el espacio de noche con luz calida",
                    "un detalle de decoracion con textura", "la vista o el entorno"],
    "confianza": ["hero: la profesional atendiendo a un cliente con calma, con aire arriba para un titular", "retrato natural de la persona responsable en su lugar de trabajo",
                  "la consulta o despacho limpio y luminoso", "manos trabajando con cuidado (detalle del servicio)", "el equipo conversando",
                  "la recepcion del local", "un detalle de material profesional"],
    "catalogo": ["hero: el producto estrella sobre fondo de color plano con sombra dura, con aire para un titular", "el producto en uso en la vida real",
                 "tres productos de la gama juntos, composicion ordenada", "detalle de material o acabado", "packaging del producto",
                 "el producto en un ambiente de casa", "flat lay de la coleccion"],
}


# ------------------------------------------------------------------------------------------------ banco
def indice() -> list[dict]:
    return leer_json(INDICE, []) or []


def guardar_indice(items: list[dict]) -> None:
    escribir_json(INDICE, items)


def etiquetas(texto: str) -> list[str]:
    return sorted({w for w in re.findall(r"[a-z0-9ñ]+", normal(texto)) if len(w) > 2 and w not in VACIAS})


# 03/12: palabras que salen en TODOS los pedidos del kit ("For the business: quiero una web... Shot: ...") o en
# cualquier pedido: no dicen de que negocio es la foto, asi que no puntuan.
GENERICAS = {"business", "shot", "quiero", "web", "pagina", "bonita", "bonito", "nuestra", "nuestro", "negocio", "empresa"}
ADJETIVOS = {"artesanal", "artesano", "pequeno", "pequena", "familiar", "moderna", "moderno", "nueva", "nuevo", "local", "online",
             "premium", "lujo", "elegante", "barrio", "centro", "tradicional", "independiente", "boutique"}


def parecidas(a: str, b: str) -> bool:
    """Misma familia de palabra: reloj ~ relojeria, joya ~ joyeria, cafe ~ cafeteria (la corta, sin su vocal final, es
    el comienzo de la larga)."""
    corta, larga = sorted((a, b), key=len)
    raiz = corta[:-1] if len(corta) > 3 and corta[-1] in "aeiou" else corta
    if not larga.startswith(raiz):
        return False
    # raiz de 3 letras solo con oficio en -eria/-ero/-era (joya ~ joyeria, cafe ~ cafeteria; NO veta ~ veterinaria)
    return len(raiz) >= 4 or (len(raiz) == 3 and re.search(r"(eria|ero|era)s?$", larga) is not None)


def palabras(texto: str) -> list[str]:
    """Palabras con contenido EN ORDEN (etiquetas() las ordena alfabeticamente)."""
    vistas, res = set(), []
    for w in re.findall(r"[a-z0-9ñ]+", normal(texto)):
        if len(w) > 2 and w not in VACIAS and w not in GENERICAS and w not in vistas:
            vistas.add(w)
            res.append(w)
    return res


def asunto(consulta: str) -> list[str]:
    """De que negocio es el pedido del kit ('For the business: <esto>. Shot: ...'); [] si la consulta no es del kit."""
    m = re.search(r"for the business:(.*?)(shot:|$)", normal(consulta), re.S)
    return [w for w in palabras(m.group(1)) if w not in ADJETIVOS] if m else []


def negocio_de(ws: list[str]) -> str:
    """La palabra de negocio de una lista (sin adjetivos): la primera con oficio (-eria, -ista, -ador...) o la primera."""
    ws = [w for w in ws if w not in ADJETIVOS]
    return next((w for w in ws if re.search(r"(eria|ista|ador|adora|ario)$", w)), ws[0] if ws else "")


def buscar_banco(consulta: str, tipo: str = "foto", tema: str = "", minimo: float = 0.6) -> list[tuple[float, dict]]:
    q = set(etiquetas(consulta)) - GENERICAS
    if not q:
        return []
    neg = asunto(consulta)
    res = []
    for it in indice():
        if it.get("tipo") != tipo or not (BANCO / it["archivo"]).exists():
            continue
        if it.get("estado") == "no_usar":  # 29/11: piezas con fallo de IA marcadas a mano
            continue
        # una foto del kit solo vale si es del MISMO tipo de negocio (antes casaban por las palabras del plano y
        # salian helados en una relojeria). Si el negocio no se reconoce en los temas de la foto, no se usa.
        # el negocio de la foto: el de SU pedido si lo tiene (hay helados guardados con tema 'cafeteria'), si no sus temas
        suyo = asunto(it.get("que", ""))
        temas_it = [negocio_de(suyo)] if suyo else [w for t in it.get("temas", []) for w in palabras(t)]
        if neg and not any(parecidas(a, b) for a in neg for b in temas_it):
            continue
        tags = set(it.get("etiquetas", [])) - GENERICAS
        nota = len(q & tags) / len(q)
        if tema and tema not in it.get("temas", []):
            nota *= 0.7
        if nota >= minimo:
            res.append((round(nota, 2), it))
    return sorted(res, key=lambda x: (-x[0], len(x[1].get("usos", []))))


def registrar(item: dict) -> dict:
    items = [i for i in indice() if i["id"] != item["id"]] + [item]
    guardar_indice(items)
    return item


def usar(item: dict, carpeta: Path, nombre: str) -> Path:
    """Copia del banco a <carpeta>/assets/<nombre>.<ext> y apunta el uso."""
    src = BANCO / item["archivo"]
    dst = carpeta / "assets" / f"{nombre}{src.suffix}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    items = indice()
    for i in items:
        if i["id"] == item["id"]:
            i.setdefault("usos", [])
            if carpeta.name not in i["usos"]:
                i["usos"].append(carpeta.name)
    guardar_indice(items)
    if item.get("poster") and (BANCO / item["poster"]).exists():
        shutil.copy2(BANCO / item["poster"], carpeta / "assets" / f"{nombre}_poster{Path(item['poster']).suffix}")
    return dst


# ------------------------------------------------------------------------------------------------ IA (Gemini)
def cliente_gemini():
    # 02/12: GEMINI primero. GOOGLE_API_KEY puede ser la de YouTube (el cofre local la guarda con ese nombre) y no vale para Gemini.
    key = nova_claves.clave("GEMINI_API_KEY") or nova_claves.clave("GOOGLE_API_KEY")
    if not key:
        raise RuntimeError(nova_claves.falta("GEMINI_API_KEY"))
    from google import genai
    return genai.Client(api_key=key)


def prompt_foto(que: str, adn: dict | None, estilo_foto: str = "") -> str:
    partes = [que.rstrip(".") + "."]
    ef = estilo_foto or (adn or {}).get("estilo_foto", "")
    if ef:
        partes.append(f"Photographic style: {ef}.")
    if adn:
        p = adn.get("paleta", {})
        partes.append(f"Subtle color harmony with the brand colors {p.get('accent', '')} and {p.get('bg', '')} in props, walls or light, never overwhelming.")
    partes.append(CIERRE_PROMPT)
    return " ".join(partes)


AGY_BRAIN = Path.home() / ".gemini" / "antigravity-cli" / "brain"
AGY_MODELO = os.environ.get("NOVA_AGY_MODELO_FOTO", "gemini-4-hydrogen-medium")
LOTE = 4  # imagenes por llamada a agy (una conversacion: ~30k de entrada, mejor repartir el coste entre varias)


def agy_exe() -> str:
    for p in (shutil.which("agy"), Path.home() / "agy" / "bin" / "agy.exe", Path(os.environ.get("LOCALAPPDATA", "")) / "agy" / "bin" / "agy.exe"):
        if p and Path(p).exists():
            return str(p)
    raise RuntimeError("no encuentro la CLI agy (ver herramientas/director/LEEME.md)")


SIN_CUPO = BANCO / "_agy_sin_cupo.json"  # {"hasta": epoch}: Antigravity dijo "exhausted your capacity" -> no insistir


def agy_con_cupo() -> bool:
    d = leer_json(SIN_CUPO, {}) or {}
    return time.time() >= float(d.get("hasta", 0))


def apuntar_sin_cupo(desde: float) -> str:
    """Lee el log de la CLI: si la herramienta de imagenes dio 429, guarda hasta cuando no hay cupo."""
    log = Path.home() / ".gemini" / "antigravity-cli" / "cli.log"
    try:
        texto = log.read_text(encoding="utf-8", errors="replace")[-400000:]
    except OSError:
        return ""
    m = None
    for m in re.finditer(r"generate_image\.go.*?exhausted your capacity.*?reset after (?:(\d+)h)?(?:(\d+)m)?", texto):
        pass
    if not m:
        return ""
    horas, mins = int(m.group(1) or 0), int(m.group(2) or 0)
    hasta = time.time() + horas * 3600 + mins * 60
    escribir_json(SIN_CUPO, {"hasta": hasta, "hasta_texto": time.strftime("%d/%m %H:%M", time.localtime(hasta)), "visto": time.strftime("%d/%m %H:%M")})
    return time.strftime("%H:%M", time.localtime(hasta))


def lote_agy(peticiones: list[dict], trabajo: Path) -> dict[str, Path]:
    """Genera varias imagenes en UNA conversacion de la CLI de Antigravity (gasta del cupo de Antigravity del usuario).
    peticiones: [{"nombre": "nova_xxx", "prompt": "...", "ratio": "16:9", "desde": Path|None}]. Devuelve {nombre: ruta}.
    La herramienta de imagenes de Antigravity guarda en antigravity-cli/brain/<conversacion>/<nombre>_<n>.jpg."""
    trabajo.mkdir(parents=True, exist_ok=True)
    lineas = []
    for i, p in enumerate(peticiones, 1):
        ref = f" Usa como imagen de referencia {p['desde']} (misma escena, mismo encuadre)." if p.get("desde") else ""
        lineas.append(f"{i}. Nombre de la imagen: {p['nombre']} · formato {p.get('ratio', '16:9')} · {p['prompt']}{ref}")
    prompt = ("[NOVA · BANCO DE MEDIOS] Usa SOLO tu herramienta de GENERAR IMAGENES. No ejecutes comandos, no escribas codigo, "
              f"no busques en internet. Genera exactamente {len(peticiones)} imagenes, UNA por linea, con el nombre indicado "
              "(sin variantes extra). Fotografia realista y profesional, sin textos ni logos.\n" + "\n".join(lineas)
              + "\nAl terminar responde solo con la lista de nombres generados.")
    confiables = [str(trabajo)] + sorted({str(Path(p["desde"]).parent) for p in peticiones if p.get("desde")})
    cmd = [agy_exe(), "-p", prompt, "--model", AGY_MODELO, "--output-format", "json",
           "--settings", json.dumps({"trustedWorkspaces": confiables}), "--print-timeout", f"{240 * len(peticiones)}s"]
    r = subprocess.run(cmd, cwd=trabajo, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=260 * len(peticiones) + 60, creationflags=SIN_VENTANA)
    try:
        info = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise RuntimeError(f"agy no devolvio JSON (codigo {r.returncode}): {(r.stderr or r.stdout)[-300:]}")
    carpeta = AGY_BRAIN / str(info.get("conversation_id", ""))
    hechas = {}
    for p in peticiones:
        cand = sorted(carpeta.glob(f"{p['nombre']}*.*"), key=lambda f: f.stat().st_mtime) if carpeta.exists() else []
        cand = [c for c in cand if c.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
        if cand:
            hechas[p["nombre"]] = cand[0]
    if len(hechas) < len(peticiones):
        hasta = apuntar_sin_cupo(0)
        if hasta:
            print(f"[AGY] Antigravity sin cupo de imagenes hasta las {hasta}: se usa el banco y fotos libres")
    uso = info.get("usage") or {}
    print(f"[AGY] {len(hechas)}/{len(peticiones)} imagenes · {info.get('duration_seconds', 0):.0f} s · entrada {uso.get('input_tokens', 0)} "
          f"(+{uso.get('cache_read_tokens', 0)} cache), salida {uso.get('output_tokens', 0)}")
    return hechas


AVISO_FLOW = "Para Flow: sigue GUIA_FLOW.md (por la extension de Brave)"


def generar_imagen(prompt: str, ratio: str = "16:9", alta: bool = False, desde: Path | None = None) -> tuple[bytes, str]:
    """Una imagen. Orden de generadores: NOVA_GENERADOR (por defecto 'agy,api')."""
    errores = []
    for gen in os.environ.get("NOVA_GENERADOR", "agy,api").split(","):
        try:
            if gen.strip() == "flow" and not desde:  # Google Flow por el Brave del usuario (0 puntos)
                import flow as FL
                if FL.disponible()[0]:
                    hechos = FL.generar(prompt, "foto", ratio if ratio in FL.RATIOS else "16:9", 1)
                    if hechos:
                        return hechos[0]["datos"], "Google Flow (Nano Banana 2.1)"
                errores.append("flow: no disponible")
                print(AVISO_FLOW)
            elif gen.strip() == "agy":
                if not agy_con_cupo():
                    errores.append(f"agy: sin cupo de imagenes hasta {(leer_json(SIN_CUPO, {}) or {}).get('hasta_texto', '?')}")
                    continue
                nombre = "nova_" + hashlib.md5(f"{prompt}{time.time()}".encode()).hexdigest()[:8]
                hechas = lote_agy([{"nombre": nombre, "prompt": prompt, "ratio": ratio, "desde": desde}], BANCO / "_trabajo")
                if nombre in hechas:
                    return hechas[nombre].read_bytes(), f"Antigravity agy ({AGY_MODELO})"
                errores.append("agy: no genero la imagen")
            elif gen.strip() == "api":
                return generar_imagen_api(prompt, ratio, alta, desde)
        except Exception as ex:
            errores.append(f"{gen}: {str(ex)[:160]}")
    raise RuntimeError(" | ".join(errores))


def generar_imagen_api(prompt: str, ratio: str = "16:9", alta: bool = False, desde: Path | None = None) -> tuple[bytes, str]:
    from google.genai import types
    c = cliente_gemini()
    modelo = MODELO_FOTO_ALTA if alta else MODELO_FOTO
    contenido: list = [prompt]
    if desde:
        mime = "image/png" if desde.suffix.lower() == ".png" else "image/webp" if desde.suffix.lower() == ".webp" else "image/jpeg"
        contenido = [types.Part.from_bytes(data=desde.read_bytes(), mime_type=mime), prompt]
    try:
        cfg = types.GenerateContentConfig(response_modalities=["IMAGE"], image_config=types.ImageConfig(aspect_ratio=ratio))
    except Exception:
        cfg = types.GenerateContentConfig(response_modalities=["IMAGE"])
    ultimo = None
    for intento in range(3):
        try:
            r = c.models.generate_content(model=modelo, contents=contenido, config=cfg)
            for parte in (r.candidates[0].content.parts if r.candidates else []):
                if getattr(parte, "inline_data", None) and parte.inline_data.data:
                    return parte.inline_data.data, modelo
            ultimo = RuntimeError("la respuesta no trae imagen (filtro de seguridad o prompt raro)")
        except Exception as ex:  # 429/503: esperar y reintentar
            ultimo = ex
            time.sleep(4 + intento * 6)
    raise RuntimeError(f"{type(ultimo).__name__}: {str(ultimo)[:200]}")


def a_webp(datos: bytes, destino: Path, ancho_max: int = 2400) -> tuple[int, int]:
    from PIL import Image
    im = Image.open(io.BytesIO(datos)).convert("RGB")
    if im.width > ancho_max:
        im = im.resize((ancho_max, round(im.height * ancho_max / im.width)), Image.LANCZOS)
    destino.parent.mkdir(parents=True, exist_ok=True)
    im.save(destino, "WEBP", quality=84, method=5)
    return im.width, im.height


def nueva_foto(que: str, adn: dict | None, tema: str, ratio: str, alta: bool, desde: Path | None, estilo_foto: str = "") -> dict:
    prompt = prompt_foto(que, adn, estilo_foto)
    if desde:
        prompt = f"Using the provided photo as the base, keep the exact same scene, composition and camera angle. {que}. {CIERRE_PROMPT}"
    datos_img, modelo = generar_imagen(prompt, ratio, alta, desde)
    fid = time.strftime("%Y%m%d") + "_" + hashlib.md5((prompt + str(time.time())).encode()).hexdigest()[:8]
    archivo = Path("fotos") / f"{fid}.webp"
    w, h = a_webp(datos_img, BANCO / archivo)
    return registrar({"id": fid, "tipo": "foto", "archivo": archivo.as_posix(), "ancho": w, "alto": h, "ratio": ratio,
                      "que": que, "prompt": prompt, "estilo_foto": estilo_foto or (adn or {}).get("estilo_foto", ""),
                      "temas": [t for t in [tema] if t], "etiquetas": etiquetas(f"{que} {tema} {estilo_foto}"),
                      "origen": f"IA ({modelo})", "licencia": "generada por Nova (uso libre en las webs de Nova)",
                      "desde": desde.name if desde else "", "fecha": time.strftime("%Y-%m-%d %H:%M"), "usos": []})


# ------------------------------------------------------------------------------------------------ video
def ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg") or "ffmpeg"


def video_desde_foto(foto: Path, destino: Path, segundos: int = 6) -> None:
    """Movimiento lento de camara (empuje + leve desplazamiento) a 1920x1080, h264, sin audio, < 6 MB."""
    frames = segundos * 30
    vf = (f"scale=3840:-2,zoompan=z='1+0.10*on/{frames}':x='iw/2-(iw/zoom/2)+on*0.6':y='ih/2-(ih/zoom/2)':d={frames}:s=1920x1080:fps=30,"
          "format=yuv420p")
    destino.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-loop", "1", "-i", str(foto), "-vf", vf, "-t", str(segundos),
                    "-c:v", "libx264", "-preset", "slow", "-crf", "26", "-movflags", "+faststart", "-an", str(destino)],
                   check=True, creationflags=SIN_VENTANA)


def video_pexels(que: str, destino: Path) -> dict | None:
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return None
    url = "https://api.pexels.com/videos/search?" + urllib.parse.urlencode({"query": que, "orientation": "landscape", "size": "medium", "per_page": 6})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": key, "User-Agent": "NovaDiseno/1.0"}), timeout=20) as r:
            vids = json.loads(r.read()).get("videos", [])
    except Exception:
        return None
    for v in vids:
        if not 5 <= v.get("duration", 0) <= 30:
            continue
        fs = sorted([f for f in v.get("video_files", []) if f.get("width") and 1280 <= f["width"] <= 1920 and f.get("file_type") == "video/mp4"],
                    key=lambda f: -f["width"])
        if fs:
            urllib.request.urlretrieve(fs[0]["link"], destino)
            return {"credito": f"{v.get('user', {}).get('name', '')} / Pexels", "fuente": v.get("url", "")}
    return None


def nuevo_video(carpeta: Path, que: str, desde: Path | None, tema: str, segundos: int, adn: dict | None) -> dict:
    vid = time.strftime("%Y%m%d") + "_" + hashlib.md5((que + str(time.time())).encode()).hexdigest()[:8]
    archivo = Path("videos") / f"{vid}.mp4"
    (BANCO / "videos").mkdir(parents=True, exist_ok=True)
    info = None if desde else video_pexels(que, BANCO / archivo)
    poster = ""
    if info:
        origen, licencia = "Pexels", f"Pexels License · {info['credito']}"
    else:
        if not desde:  # foto base: del banco o nueva
            hit = buscar_banco(que, "foto", tema)
            base = BANCO / hit[0][1]["archivo"] if hit else BANCO / nueva_foto(que, adn, tema, "16:9", False, None)["archivo"]
        else:
            base = desde
        video_desde_foto(base, BANCO / archivo, segundos)
        poster_rel = Path("videos") / f"{vid}_poster.webp"
        shutil.copy2(base, BANCO / poster_rel) if base.suffix == ".webp" else a_webp(base.read_bytes(), BANCO / poster_rel)
        poster = poster_rel.as_posix()
        origen, licencia = "local (FFmpeg desde foto)", "generado por Nova"
    return registrar({"id": vid, "tipo": "video", "archivo": archivo.as_posix(), "poster": poster, "que": que, "temas": [t for t in [tema] if t],
                      "etiquetas": etiquetas(f"{que} {tema}"), "origen": origen, "licencia": licencia,
                      "segundos": segundos, "fecha": time.strftime("%Y-%m-%d %H:%M"), "usos": []})


# ------------------------------------------------------------------------------------------------ ordenes
def contexto(carpeta: Path) -> tuple[dict | None, str]:
    adn = leer_json(carpeta / "diseno" / "adn.json")
    brief = leer_json(carpeta / "diseno" / "brief.json") or {}
    tema = normal((brief.get("negocio") or {}).get("receta") or (brief.get("negocio") or {}).get("categoria") or "")
    if not tema:
        tema = tema_del_pedido(brief.get("pedido", ""))
    return adn, tema


def tema_del_pedido(pedido: str) -> str:
    """El negocio del pedido: antes era la primera palabra por orden alfabetico ('artesanal' en 'mi relojeria
    artesanal'), y con ese tema se guardaban las fotos nuevas. Ahora: un tema que ya este en el banco, o una palabra de
    negocio (-eria, -ista, -ador...), o la primera palabra que no sea un adjetivo."""
    ws = [w for w in palabras(pedido) if w not in ADJETIVOS]
    if not ws:
        return ""
    conocidos = {w for it in indice() for t in it.get("temas", []) for w in palabras(t)}
    for w in ws:
        if any(parecidas(w, c) for c in conocidos):
            return w
    return next((w for w in ws if re.search(r"(eria|ista|ador|adora|ario|eria)$", w)), ws[0])


def orden_buscar(a) -> int:
    hits = buscar_banco(a.consulta, a.tipo, minimo=0.3)
    for nota, it in hits[:12]:
        print(f"{nota:.2f}  {BANCO / it['archivo']}  · {it['que'][:80]}  · usos {len(it.get('usos', []))}")
    print(f"[BANCO] {len(hits)} resultados")
    return 0


def obtener_foto(carpeta: Path, que: str, nombre: str, ratio: str = "16:9", alta: bool = False, nuevo: bool = False,
                 desde: Path | None = None, estilo_foto: str = "") -> tuple[Path, dict, bool]:
    adn, tema = contexto(carpeta)
    if not nuevo and not desde:
        hits = buscar_banco(que, "foto", tema)
        hits = [h for h in hits if carpeta.name not in h[1].get("usos", [])] or hits
        if hits:
            return usar(hits[0][1], carpeta, nombre), hits[0][1], False
    item = nueva_foto(que, adn, tema, ratio, alta, desde, estilo_foto)
    return usar(item, carpeta, nombre), item, True


def orden_foto(a) -> int:
    carpeta = Path(a.carpeta).resolve()
    ruta, item, nueva = obtener_foto(carpeta, a.que, a.nombre, a.ratio, a.calidad == "alta", a.nuevo,
                                     Path(a.desde).resolve() if a.desde else None, a.estilo_foto)
    print(f"[FOTO] {'GENERADA y guardada en el banco' if nueva else 'REUTILIZADA del banco'}: {ruta} ({item['origen']})")
    return 0


def orden_video(a) -> int:
    carpeta = Path(a.carpeta).resolve()
    adn, tema = contexto(carpeta)
    hit = None if a.desde else (buscar_banco(a.que, "video", tema) or [None])[0]
    item = hit[1] if hit else nuevo_video(carpeta, a.que, Path(a.desde).resolve() if a.desde else None, tema, a.segundos, adn)
    ruta = usar(item, carpeta, a.nombre)
    print(f"[VIDEO] {'REUTILIZADO del banco' if hit else 'NUEVO y guardado en el banco'}: {ruta} ({item['origen']})")
    return 0


def kit(carpeta: Path, n: int = 6, con_video: bool = False) -> dict:
    """Juego de fotos para una web: hero + n-1 planos segun lo que compra el cliente. Primero el banco; lo que falte se
    genera en LOTES (una conversacion de agy cada 4 fotos). Devuelve {fotos, video, nuevas, reusadas}."""
    brief = leer_json(carpeta / "diseno" / "brief.json") or {}
    adn, tema = contexto(carpeta)
    neg = brief.get("negocio") or {}
    negocio = f"{brief.get('pedido', '')}".strip()
    planos = PLANOS.get(brief.get("que_compra", "producto"), PLANOS["producto"])[:max(2, n)]
    pedidos = []  # (i, nombre, que, ratio)
    for i, plano in enumerate(planos):
        pedidos.append((i, "hero" if i == 0 else f"foto_{i:02d}",
                        f"For the business: {negocio} ({neg.get('nombre', '')}). Shot: {plano.replace('hero: ', '')}",
                        "16:9" if i == 0 else ("4:5" if i % 2 else "3:2")))
    elegidas: dict[int, tuple[Path, dict, bool]] = {}
    faltan = []
    usados_aqui: set[str] = set()
    for i, nombre, que, ratio in pedidos:
        hits = [h for h in buscar_banco(que, "foto", tema) if h[1]["id"] not in usados_aqui]
        if hits:
            usados_aqui.add(hits[0][1]["id"])
            elegidas[i] = (usar(hits[0][1], carpeta, nombre), hits[0][1], False)
        else:
            faltan.append((i, nombre, que, ratio))
    # 28/11 tarde: GOOGLE FLOW (solo si NOVA_GENERADOR lleva flow) por el Brave del usuario (Nano Banana, 0 puntos, ventana aparte sin quitarle el foco)
    if faltan and "flow" in os.environ.get("NOVA_GENERADOR", "agy,api"):
        try:
            import flow as FL
            if FL.disponible()[0]:
                fallos = 0
                for i, nombre, que, ratio in list(faltan):
                    try:
                        hechos = FL.generar(prompt_foto(que, adn), "foto", ratio if ratio in FL.RATIOS else "16:9", 1)
                        fallos = 0
                    except FL.FlowError as ex:
                        print(f"[KIT] Flow ({nombre}): {ex}")
                        fallos += 1
                        if fallos >= 2 or "MINIMIZADA" in str(ex):
                            break
                        continue
                    if hechos:
                        fid = time.strftime("%Y%m%d_%H%M%S") + f"_flow_{nombre}"
                        archivo = Path("fotos") / f"{fid}.webp"
                        w, h = a_webp(hechos[0]["datos"], BANCO / archivo)
                        item = registrar({"id": fid, "tipo": "foto", "archivo": archivo.as_posix(), "ancho": w, "alto": h, "ratio": ratio,
                                          "que": que, "prompt": prompt_foto(que, adn), "estilo_foto": (adn or {}).get("estilo_foto", ""),
                                          "temas": [t for t in [tema] if t], "etiquetas": etiquetas(f"{que} {tema}"),
                                          "origen": "Google Flow (Nano Banana 2.1)", "licencia": "generada con Google AI Pro del usuario",
                                          "fecha": time.strftime("%Y-%m-%d %H:%M"), "usos": []})
                        elegidas[i] = (usar(item, carpeta, nombre), item, True)
                        faltan.remove((i, nombre, que, ratio))
                        print(f"[KIT] {nombre}: Google Flow")
        except ImportError:
            pass
    if faltan and "agy" in os.environ.get("NOVA_GENERADOR", "agy,api"):
        for k in range(0, len(faltan), LOTE):
            if not agy_con_cupo():
                print(f"[KIT] Antigravity sin cupo de imagenes hasta {(leer_json(SIN_CUPO, {}) or {}).get('hasta_texto', '?')}: "
                      "lo que falte sale del banco o de fotos libres")
                break
            trozo = faltan[k:k + LOTE]
            peticiones = [{"nombre": f"nova_{carpeta.name[:12]}_{nombre}_{int(time.time()) % 100000}", "prompt": prompt_foto(que, adn),
                           "ratio": ratio, "i": i} for i, nombre, que, ratio in trozo]
            try:
                hechas = lote_agy(peticiones, BANCO / "_trabajo")
            except Exception as ex:
                print(f"[KIT] lote agy fallo: {ex}")
                hechas = {}
            for p, (i, nombre, que, ratio) in zip(peticiones, trozo, strict=False):
                if p["nombre"] not in hechas:
                    continue
                fid = time.strftime("%Y%m%d") + "_" + hashlib.md5(p["nombre"].encode()).hexdigest()[:8]
                archivo = Path("fotos") / f"{fid}.webp"
                w, h = a_webp(hechas[p["nombre"]].read_bytes(), BANCO / archivo)
                item = registrar({"id": fid, "tipo": "foto", "archivo": archivo.as_posix(), "ancho": w, "alto": h, "ratio": ratio,
                                  "que": que, "prompt": p["prompt"], "estilo_foto": (adn or {}).get("estilo_foto", ""),
                                  "temas": [t for t in [tema] if t], "etiquetas": etiquetas(f"{que} {tema}"),
                                  "origen": f"IA (Antigravity agy, {AGY_MODELO})", "licencia": "generada por Nova (uso libre en las webs de Nova)",
                                  "fecha": time.strftime("%Y-%m-%d %H:%M"), "usos": []})
                elegidas[i] = (usar(item, carpeta, nombre), item, True)
    reintentar = [f for f in faltan if f[0] not in elegidas] if (os.environ.get("NOVA_GENERADOR", "agy,api") != "ninguno"
                                                                  and agy_con_cupo()) else []
    for i, nombre, que, ratio in reintentar:  # lo que el lote no hizo: de una en una (agy/api)
        try:
            elegidas[i] = obtener_foto(carpeta, que, nombre, ratio, alta=(i == 0), nuevo=True)
        except Exception as ex:
            print(f"[KIT] {nombre}: no se pudo ({ex})")
    fotos, nuevas, reusadas = [], 0, 0
    for i in sorted(elegidas):
        ruta, item, nueva = elegidas[i]
        nuevas += nueva
        reusadas += not nueva
        alt = re.sub(r"^.*Shot: ", "", item["que"]).replace("hero: ", "")
        fotos.append({"src": f"assets/{ruta.name}", "alt": alt[:120], "credito": "", "origen": item["origen"]})
    video = None
    if con_video and fotos:
        try:
            hero = carpeta / fotos[0]["src"]
            item = nuevo_video(carpeta, f"{negocio} ambiente", hero, contexto(carpeta)[1], 6, None)
            ruta = usar(item, carpeta, "hero_video")
            video = {"src": f"assets/{ruta.name}", "poster": f"assets/{fotos[0]['src'].split('/')[-1]}"}
        except Exception as ex:
            print(f"[KIT] video: no se pudo ({ex})")
    resultado = {"fotos": fotos, "video": video, "nuevas": nuevas, "reusadas": reusadas}
    escribir_json(carpeta_diseno(carpeta) / "medios.json", resultado)
    return resultado


def orden_kit(a) -> int:
    carpeta = Path(a.carpeta).resolve()
    r = kit(carpeta, a.n, a.video)
    print(f"[KIT] {len(r['fotos'])} fotos ({r['nuevas']} generadas, {r['reusadas']} del banco){' + video' if r['video'] else ''} -> {carpeta / 'assets'}")
    return 0 if r["fotos"] else 1


def orden_lista(_a) -> int:
    items = indice()
    fotos = [i for i in items if i["tipo"] == "foto"]
    vids = [i for i in items if i["tipo"] == "video"]
    temas: dict[str, int] = {}
    for i in items:
        for t in i.get("temas", []):
            temas[t] = temas.get(t, 0) + 1
    print(f"[BANCO] {BANCO}: {len(fotos)} fotos, {len(vids)} videos. Temas: " + ", ".join(f"{k} ({v})" for k, v in sorted(temas.items(), key=lambda x: -x[1])))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Banco de medios + generador de fotos/videos de Nova")
    sub = ap.add_subparsers(dest="orden", required=True)
    p = sub.add_parser("buscar")
    p.add_argument("consulta")
    p.add_argument("--tipo", default="foto", choices=["foto", "video"])
    p = sub.add_parser("foto")
    p.add_argument("carpeta")
    p.add_argument("--que", required=True)
    p.add_argument("--nombre", default="foto")
    p.add_argument("--ratio", default="16:9")
    p.add_argument("--calidad", default="normal", choices=["normal", "alta"])
    p.add_argument("--estilo-foto", default="")
    p.add_argument("--nuevo", action="store_true", help="no reutilizar del banco")
    p.add_argument("--desde", default="", help="foto base para una variante (p. ej. la misma escena de noche)")
    p = sub.add_parser("video")
    p.add_argument("carpeta")
    p.add_argument("--que", required=True)
    p.add_argument("--nombre", default="video")
    p.add_argument("--desde", default="")
    p.add_argument("--segundos", type=int, default=6)
    p = sub.add_parser("kit")
    p.add_argument("carpeta")
    p.add_argument("--n", type=int, default=6)
    p.add_argument("--video", action="store_true")
    sub.add_parser("lista")
    a = ap.parse_args()
    return {"buscar": orden_buscar, "foto": orden_foto, "video": orden_video, "kit": orden_kit, "lista": orden_lista}[a.orden](a)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
