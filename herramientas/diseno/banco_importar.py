"""Mete en el BANCO DE MEDIOS lo que el usuario genero a mano (Flow, AI Studio...) para reutilizarlo en otras webs, y rehace la
GALERIA (banco_medios/galeria.html) para verlo todo de un vistazo.
Uso:
  python banco_importar.py video <archivo.mp4> "<que es>" [--tema cafeteria] [--licencia "..."]
  python banco_importar.py foto  <archivo.webp|png|jpg> "<que es>" [--tema ...]
  python banco_importar.py galeria          (solo rehace la galeria)
Los videos se guardan en banco_medios/videos/ (original) + version web ligera (H.264 sin audio) + poster.
29/11 (Claude, el usuario: "dime donde descargar todo para usarlo como galeria para otras cosas")."""
import html
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generar as G  # noqa: E402
from comun import hash_archivo, retirar_de_descargas  # noqa: E402

BANCO = G.BANCO


def importar(tipo: str, archivo: Path, que: str, tema: str, licencia: str) -> dict:
    fid = time.strftime("%Y%m%d_%H%M%S") + "_" + tipo[0] + archivo.stem[-8:].replace(" ", "")
    if tipo == "video":
        dst = BANCO / "videos" / f"{fid}.mp4"; dst.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(archivo), "-an", "-c:v", "libx264", "-preset", "slow", "-crf", "24",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dst)], check=True)
        poster = BANCO / "videos" / f"{fid}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "0.5", "-i", str(dst), "-frames:v", "1", "-vf", "scale=960:-2", str(poster)], check=True)
        sondeo = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height:format=duration", "-of", "json", str(dst)],
                                           capture_output=True, text=True).stdout)
        w, h = sondeo["streams"][0]["width"], sondeo["streams"][0]["height"]
        extra = {"poster": f"videos/{fid}.jpg", "duracion": round(float(sondeo["format"]["duration"]), 1)}
        arch = f"videos/{fid}.mp4"
    else:
        dst = BANCO / "fotos" / f"{fid}.webp"
        w, h = G.a_webp(archivo.read_bytes(), dst)
        extra, arch = {}, f"fotos/{fid}.webp"
    item = {"id": fid, "tipo": tipo, "archivo": arch, "ancho": w, "alto": h, "que": que, "prompt": que,
            "temas": [t for t in [tema] if t], "etiquetas": G.etiquetas(f"{que} {tema}"), "origen": "Google Flow (generado por el autor)",
            "licencia": licencia, "fecha": time.strftime("%Y-%m-%d %H:%M"), "usos": [], **extra}
    item["hash_origen"] = hash_archivo(archivo)
    item = G.registrar(item)
    if retirar_de_descargas(archivo):  # 29/11: ya esta en el banco -> la copia de Descargas a la papelera
        print(f"[descargas] {archivo.name} -> papelera (guardado en el banco)")
    return item


def galeria() -> Path:
    items = sorted(G.indice(), key=lambda i: i.get("fecha", ""), reverse=True)
    temas = sorted({t for i in items for t in i.get("temas", [])})
    tarjetas = []
    for i in items:
        que = html.escape((i.get("que") or "").split(". ")[0][:140])
        datos = f'data-tipo="{i["tipo"]}" data-temas="{html.escape(" ".join(i.get("temas", [])))}"'
        if i["tipo"] == "video":
            media = f'<video src="{i["archivo"]}" poster="{i.get("poster", "")}" muted loop playsinline preload="none"></video><span class="sello">VÍDEO {i.get("duracion", "")} s</span>'
        else:
            media = f'<img src="{i["archivo"]}" alt="{que}" loading="lazy">'
        usos = ", ".join(i.get("usos", [])) or "sin usar"
        tarjetas.append(f'<figure {datos}><a href="{i["archivo"]}" target="_blank" rel="noopener">{media}</a><figcaption><b>{que}</b>'
                        f'<span>{i.get("ancho")}×{i.get("alto")} · {html.escape(usos)}</span><code>{i["id"]}</code></figcaption></figure>')
    botones = "".join(f'<button data-f="{html.escape(t)}">{html.escape(t)}</button>' for t in temas)
    pagina = f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Banco de medios</title>
<style>:root{{--f:#f4f1ec;--t:#1d1914;--s:#6d655c}}body{{margin:0;background:var(--f);color:var(--t);font:14px/1.45 system-ui,sans-serif}}
header{{position:sticky;top:0;z-index:2;background:rgb(244 241 236 / .92);backdrop-filter:blur(8px);padding:18px 20px;border-bottom:1px solid #e2dbd0}}
h1{{margin:0 0 10px;font-size:24px}}.filtros{{display:flex;gap:6px;flex-wrap:wrap}}button{{border:1px solid #d6cdbf;background:#fff;border-radius:999px;padding:6px 14px;cursor:pointer;font:inherit}}
button.on{{background:var(--t);color:#fff;border-color:var(--t)}}main{{padding:20px;columns:4 300px;column-gap:16px}}
figure{{break-inside:avoid;margin:0 0 16px;background:#fff;border-radius:12px;overflow:hidden;box-shadow:0 1px 3px rgb(0 0 0 / .06)}}
figure img,figure video{{display:block;width:100%;height:auto}}figure a{{position:relative;display:block}}.sello{{position:absolute;left:10px;top:10px;background:#000c;color:#fff;font-size:11px;padding:3px 8px;border-radius:999px}}
figcaption{{display:grid;gap:3px;padding:10px 12px 12px}}figcaption span{{color:var(--s);font-size:12px}}code{{font-size:11px;color:#9b9186}}</style></head>
<body><header><h1>Banco de medios · {len(items)} piezas</h1><div class="filtros"><button class="on" data-f="">Todo</button><button data-f="foto">Fotos</button><button data-f="video">Vídeos</button>{botones}</div></header>
<main>{"".join(tarjetas)}</main>
<script>document.querySelectorAll("video").forEach(v=>{{v.addEventListener("mouseenter",()=>{{v.preload="auto";v.play().catch(()=>{{}});}});v.addEventListener("mouseleave",()=>v.pause());}});
document.querySelectorAll(".filtros button").forEach(b=>b.addEventListener("click",()=>{{document.querySelectorAll(".filtros button").forEach(x=>x.classList.toggle("on",x===b));const f=b.dataset.f;
document.querySelectorAll("main figure").forEach(fg=>{{fg.hidden=!!f&&fg.dataset.tipo!==f&&!fg.dataset.temas.split(" ").includes(f);}});}}));</script></body></html>'''
    dst = BANCO / "galeria.html"
    dst.write_text(pagina, encoding="utf-8")
    return dst


if __name__ == "__main__":
    a = sys.argv[1:]
    op = lambda k, d: a[a.index(k) + 1] if k in a else d  # noqa: E731
    if a and a[0] in ("video", "foto"):
        it = importar(a[0], Path(a[1]), a[2], op("--tema", ""), op("--licencia", "generado con la suscripcion Google AI Pro del autor"))
        print(f"[banco] {it['id']} {it['archivo']}")
    print(f"[galeria] {galeria()}")
