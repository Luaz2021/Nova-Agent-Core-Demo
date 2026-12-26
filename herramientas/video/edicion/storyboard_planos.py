"""Storyboard por planos: guion JSON -> prompts para Google Flow/Veo -> montaje con kdenlive_mlt.

  python storyboard_planos.py planificar --guion G.json --salida DIR
  python storyboard_planos.py montar --guion G.json --clips DIR_CLIPS --proyecto P.mlt [--fundido S] [--edl X.edl] [--render X.mp4]

Guion (JSON): titulo, formato ("9:16"), biblia_personaje, estilo_visual y planos[] con id, duracion_s, encuadre, camara,
accion, luz y, opcionales, continuidad, seed y archivo (nombre del clip si no es <id>.mp4).
planificar escribe en DIR: lista_planos.md (un prompt por plano, con la biblia de personaje repetida para que el
personaje sea consistente), planos.json (prompts, semillas, duraciones) y clips_kdenlive.txt (una linea por plano,
formato de kdenlive_mlt: RUTA@0-DURACION). Los clips generados se guardan en DIR\\clips\\<id>.mp4.
montar busca los clips, recorta cada uno a su duracion_s y reutiliza kdenlive_mlt (escribir_mlt, escribir_edl, renderizar).
Si faltan clips sale con codigo 2 y los lista. Si un clip es mas corto que duracion_s, avisa y usa su duracion real.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _comun import sonda  # noqa: E402
import kdenlive_mlt  # noqa: E402

CLAVES = ("titulo", "formato", "biblia_personaje", "estilo_visual")
CAMPOS_PLANO = ("id", "encuadre", "camara", "accion", "luz")
ID_OK = re.compile(r"^[A-Za-z0-9_.-]+$")
NEGATIVO = "blurry, deformed hands, flickering face, watermark, text artifacts"
FPS = 30


def validar_guion(guion):
    """Devuelve la lista de errores (vacia si el guion es valido)."""
    if not isinstance(guion, dict):
        return ["El guion debe ser un objeto JSON."]
    err = []
    for c in CLAVES:
        if not isinstance(guion.get(c), str) or not guion[c].strip():
            err.append("Falta la clave de texto obligatoria '%s'." % c)
    if isinstance(guion.get("formato"), str) and not re.match(r"^\d+:\d+$", guion["formato"].strip()):
        err.append("'formato' debe ser como '16:9' o '9:16' (es %r)." % guion["formato"])
    planos = guion.get("planos")
    if not isinstance(planos, list) or not planos:
        err.append("'planos' debe ser una lista no vacia.")
        return err
    vistos = set()
    for n, p in enumerate(planos, 1):
        if not isinstance(p, dict):
            err.append("Plano #%d: debe ser un objeto." % n)
            continue
        for c in CAMPOS_PLANO:
            if not isinstance(p.get(c), str) or not p[c].strip():
                err.append("Plano #%d: falta '%s'." % (n, c))
        pid = p.get("id")
        if isinstance(pid, str) and pid.strip():
            if not ID_OK.match(pid):
                err.append("Plano #%d: id %r solo admite letras, numeros, _ - ." % (n, pid))
            if pid in vistos:
                err.append("Plano #%d: id repetido %r." % (n, pid))
            vistos.add(pid)
        d = p.get("duracion_s")
        if isinstance(d, bool) or not isinstance(d, (int, float)) or d <= 0:
            err.append("Plano #%d: 'duracion_s' debe ser un numero mayor que 0." % n)
        if "seed" in p and (isinstance(p["seed"], bool) or not isinstance(p["seed"], int)):
            err.append("Plano #%d: 'seed' debe ser un entero." % n)
        if "archivo" in p and (not isinstance(p["archivo"], str) or not p["archivo"].strip()):
            err.append("Plano #%d: 'archivo' debe ser un texto no vacio." % n)
        if "continuidad" in p and not isinstance(p["continuidad"], str):
            err.append("Plano #%d: 'continuidad' debe ser texto." % n)
    return err


def cargar_guion(ruta):
    """Lee y valida; ante error imprime los problemas y sale con codigo 1."""
    try:
        guion = json.loads(Path(ruta).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit("[error] No se puede leer el guion %s: %s" % (ruta, e))
    err = validar_guion(guion)
    if err:
        for e in err:
            print("[error] %s" % e, file=sys.stderr)
        sys.exit(1)
    return guion


def prompt_plano(guion, p):
    partes = [guion["estilo_visual"].strip(), guion["biblia_personaje"].strip(),
              "Shot: %s" % p["encuadre"].strip(), "Camera: %s" % p["camara"].strip(),
              "Action: %s" % p["accion"].strip(), "Lighting: %s" % p["luz"].strip()]
    if p.get("continuidad", "").strip():
        partes.append("End frame continuity: %s" % p["continuidad"].strip())
    return ". ".join(x.rstrip(".") for x in partes) + "."


def nombre_clip(p):
    return Path(p.get("archivo") or ("%s.mp4" % p["id"])).name


def dimensiones(formato, lado=1280):
    """'16:9' -> (1280, 720); '9:16' -> (720, 1280). Lados pares."""
    a, b = (int(x) for x in formato.split(":"))
    corto = max(2, int(round(lado * min(a, b) / float(max(a, b)) / 2.0)) * 2)
    return (lado, corto) if a >= b else (corto, lado)


def planificar(guion, salida):
    salida = Path(salida).resolve()
    (salida / "clips").mkdir(parents=True, exist_ok=True)
    md = ["# Lista de planos - %s" % guion["titulo"], "",
          "- Formato: %s" % guion["formato"], "- Estilo visual: %s" % guion["estilo_visual"],
          "- Biblia de personaje (repetida en cada prompt): %s" % guion["biblia_personaje"],
          "- Guarda cada clip generado en: %s" % (salida / "clips"), ""]
    planos, lineas, total = [], [], 0.0
    for i, p in enumerate(guion["planos"], 1):
        dur = float(p["duracion_s"])
        prompt = prompt_plano(guion, p)
        seed = int(p.get("seed", 1000 + i * 37))
        archivo = nombre_clip(p)
        md += ["## %d. %s (%.1f s)" % (i, p["id"], dur), "- Archivo esperado: clips/%s" % archivo,
               "- Semilla: %d" % seed, "- Encuadre: %s" % p["encuadre"], "- Camara: %s" % p["camara"],
               "", "Prompt (copiar a Google Flow / Veo):", "", "> %s" % prompt, ""]
        planos.append({"id": p["id"], "archivo": archivo, "seed": seed, "duracion_s": dur,
                       "formato": guion["formato"], "prompt": prompt,
                       "prompt_movimiento": "%s. %s." % (p["camara"].strip().rstrip("."), p["accion"].strip().rstrip(".")),
                       "negativo": guion.get("negativo", NEGATIVO)})
        lineas.append("%s@0-%s" % (salida / "clips" / archivo, ("%g" % dur)))
        total += dur
    (salida / "lista_planos.md").write_text("\n".join(md), encoding="utf-8")
    (salida / "planos.json").write_text(json.dumps(
        {"titulo": guion["titulo"], "formato": guion["formato"], "duracion_total_s": round(total, 2), "planos": planos},
        ensure_ascii=False, indent=2), encoding="utf-8")
    (salida / "clips_kdenlive.txt").write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return {"planos": len(planos), "duracion_total_s": round(total, 2), "carpeta": str(salida)}


def montar(guion, carpeta_clips, proyecto, fundido=0.0, edl=None, render=None, aviso=print):
    """Devuelve dict con duracion, edl, render. Lanza FileNotFoundError(lista de faltantes) si faltan clips."""
    carpeta = Path(carpeta_clips)
    rutas, faltan = [], []
    for p in guion["planos"]:
        r = carpeta / nombre_clip(p)
        (rutas if r.exists() else faltan).append(r if r.exists() else (p["id"], r))
    if faltan:
        raise FileNotFoundError(faltan)
    clips = []
    for p, r in zip(guion["planos"], rutas):
        pedida, real = float(p["duracion_s"]), sonda(str(r))["duracion"]
        dur = pedida
        if real < pedida - 0.05:
            aviso("[aviso] %s dura %.2f s y el guion pide %.2f s: se usa la duracion real." % (p["id"], real, pedida))
            dur = real
        clips.append((str(r), 0.0, dur))
    ancho, alto = dimensiones(guion["formato"])
    res = {"duracion": kdenlive_mlt.escribir_mlt(proyecto, clips, ancho=ancho, alto=alto, fps=FPS, fundido=fundido)}
    if edl:
        res["edl"] = kdenlive_mlt.escribir_edl(edl, clips, fps=FPS, titulo=guion["titulo"])
    if render:
        res["render"] = kdenlive_mlt.renderizar(proyecto, render)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(prog="storyboard_planos")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("planificar", help="prompts por plano + lista de clips para kdenlive_mlt")
    a.add_argument("--guion", required=True), a.add_argument("--salida", required=True)
    b = sub.add_parser("montar", help="monta los clips generados en un proyecto MLT (+EDL, +render)")
    b.add_argument("--guion", required=True), b.add_argument("--clips", required=True)
    b.add_argument("--proyecto", required=True), b.add_argument("--edl"), b.add_argument("--render")
    b.add_argument("--fundido", type=float, default=0.0, help="segundos de fundido entre clips (0 = corte)")
    x = ap.parse_args(argv)
    guion = cargar_guion(x.guion)
    if x.cmd == "planificar":
        r = planificar(guion, x.salida)
        print("[ok] %d planos (%.1f s) en %s" % (r["planos"], r["duracion_total_s"], r["carpeta"]))
        return 0
    try:
        r = montar(guion, x.clips, x.proyecto, x.fundido, x.edl, x.render)
    except FileNotFoundError as e:
        print("[error] Faltan %d clips en %s:" % (len(e.args[0]), x.clips), file=sys.stderr)
        for pid, ruta in e.args[0]:
            print("  - %s -> %s" % (pid, ruta), file=sys.stderr)
        return 2
    except (ValueError, RuntimeError) as e:
        print("[error] %s" % e, file=sys.stderr)
        return 1
    print("[ok] proyecto: %s (%.2f s)" % (x.proyecto, r["duracion"]))
    for k in ("edl", "render"):
        if k in r:
            print("%s: %s" % (k, r[k]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
