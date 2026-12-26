"""Whisper (faster-whisper small, local) sobre las frases v2 de Ayla -> palabras_v2.json [{seg, texto, palabras:[{w,ini,fin}], dur}]."""
import json, subprocess
import numpy as np
from pathlib import Path
from faster_whisper import WhisperModel
A = Path(__file__).resolve().parent
lote = json.loads((A / "ayla_v2" / "lote.json").read_text(encoding="utf-8"))
m = WhisperModel("small", device="cpu", compute_type="int8")
out = []
for i, d in enumerate(lote):
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", d["salida"], "-f", "f32le", "-ac", "1", "-ar", "16000", "-"], capture_output=True).stdout
    segs, _ = m.transcribe(np.frombuffer(pcm, np.float32), language="es", word_timestamps=True, initial_prompt="Pompi, Tico, Claude, Blender, MCP, skill, Poly Haven.")
    pal = [{"w": w.word.strip(), "ini": round(w.start, 3), "fin": round(w.end, 3)} for s in segs for w in s.words]
    dur = len(pcm) / 4 / 16000
    print(i, "|", d["texto"], "\n   oido:", " ".join(p["w"] for p in pal), "(%.2f s)" % dur)
    out.append({"seg": i, "texto": d["texto"], "palabras": pal, "dur": round(dur, 3)})
(A / "palabras_v2.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
