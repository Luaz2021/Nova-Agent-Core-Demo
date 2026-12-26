"""OJOS CON HYDROGEN (29/11/2026, Claude con el usuario): sustituye a InternVL para MIRAR capturas.
InternVL (local) daba "OK" falsos (titulo cortado de HALTER "bien centrado", logo doble de VETA sin ver). Hydrogen (Gemini 4)
mira la imagen por la CLI de Antigravity (`agy -p`): el agente abre la imagen con su herramienta de leer archivos.

Uso:
  python ojos_hydrogen.py <imagen> [<imagen2> ...] --pregunta "..." [--modelo gemini-4-hydrogen-low] [--json]
  desde codigo: from ojos_hydrogen import mirar; texto = mirar([ruta], "pregunta")

Las imagenes se copian a una carpeta temporal propia (la unica que se marca de confianza) y se borran al acabar.
Gasta cupo de Gemini (Hydrogen x1): usalo para juzgar, no en bucles."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MODELO = "gemini-4-hydrogen-low"


def agy() -> str:
    for p in (shutil.which("agy"), Path.home() / "agy" / "bin" / "agy.exe",
              Path(os.environ.get("LOCALAPPDATA", "")) / "agy" / "bin" / "agy.exe"):
        if p and Path(p).exists():
            return str(p)
    raise SystemExit("No encuentro la CLI 'agy' de Antigravity (ver herramientas\\director\\LEEME.md).")


def mirar(imagenes: list[str | Path], pregunta: str, modelo: str = MODELO, timeout: int = 300) -> dict:
    """{ok, texto, segundos, uso} con lo que Hydrogen ve en las imagenes."""
    tmp = Path(tempfile.mkdtemp(prefix="ojos_hydrogen_"))
    try:
        nombres = []
        for i, im in enumerate(imagenes):
            p = Path(im)
            dst = tmp / f"img{i + 1}{p.suffix.lower() or '.png'}"
            shutil.copy2(p, dst)
            nombres.append(dst.name)
        prompt = (f"Abre y MIRA con atencion estas imagenes de esta carpeta: {', '.join(nombres)}. "
                  "No modifiques ni crees ningun archivo y no ejecutes comandos: solo mira y responde en espanol. "
                  f"{pregunta}")
        cmd = [agy(), "-p", prompt, "--model", modelo, "--output-format", "json",
               "--settings", json.dumps({"trustedWorkspaces": [str(tmp)]})]
        t0 = time.time()
        flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW: sin ventanas negras (el usuario)
        p = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, creationflags=flags)
        seg = round(time.time() - t0, 1)
        try:
            d = json.loads(p.stdout)
        except ValueError:
            return {"ok": False, "texto": (p.stdout or p.stderr)[-800:], "segundos": seg}
        texto = d.get("result") or d.get("response") or d.get("text") or ""
        uso = {k: v for k, v in d.items() if k not in ("result", "response", "text")}
        return {"ok": p.returncode == 0 and bool(texto), "texto": texto.strip(), "segundos": seg, "uso": uso}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    a = sys.argv[1:]
    if "--pregunta" not in a:
        print(__doc__)
        return 2
    preg = a[a.index("--pregunta") + 1]
    modelo = a[a.index("--modelo") + 1] if "--modelo" in a else MODELO
    salto = {a.index("--pregunta") + 1} | ({a.index("--modelo") + 1} if "--modelo" in a else set())
    imgs = [x for i, x in enumerate(a) if not x.startswith("--") and i not in salto]
    r = mirar(imgs, preg, modelo)
    if "--json" in a:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        print(r["texto"] if r["ok"] else f"[ojos_hydrogen] FALLO: {r['texto']}")
        print(f"\n[{modelo} · {r['segundos']} s · uso {json.dumps(r.get('uso', {}), ensure_ascii=False)[:300]}]")
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
