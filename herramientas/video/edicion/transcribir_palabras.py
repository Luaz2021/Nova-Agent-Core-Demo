"""Whisper local (faster-whisper, modelos YA descargados) -> palabras con tiempos en JSON. Lo usa reel_rapido.py.

  python transcribir_palabras.py SALIDA.json ARCHIVO1 [ARCHIVO2 ...] [--idioma es] [--modelo small]
Salta solo al entorno del destilador (~/nova_destilador/env). Una sola carga para todos los archivos.
Salida: {"ruta": [{"ini": s, "fin": s, "texto": "palabra"}, ...]}. Codigos: 2 = falta el entorno, 3 = poca RAM.
"""
import argparse
import ctypes
import json
import os
import subprocess
import sys

ENV = os.path.join(os.path.expanduser("~"), "nova_destilador", "env")
ENV_PY = os.path.join(ENV, "Scripts", "python.exe") if os.name == "nt" else os.path.join(ENV, "bin", "python")
RAM_MIN_GB = 3.0
# Un ejemplo de frase bien puntuada: sin el, Whisper cambia a veces "¿Te apetece uno? Te esperamos" por "Te apetece uno, te esperamos".
# Comprobado el 24/12 con 9 audios: recupera preguntas y no convierte afirmaciones en preguntas.
PISTA_ES = "¿Qué tal? ¡Hola a todos! ¿Te apuntas? Sí, claro."


def ram_libre_gb():
    if os.name != "nt":
        try:  # Linux; macOS no lo tiene
            return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2 ** 30
        except (AttributeError, ValueError, OSError):
            return RAM_MIN_GB  # no se sabe: no se frena

    class MS(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong) for n in ("tt", "at", "tp", "ap", "tv", "av", "ae")]
    m = MS()
    m.dwLength = ctypes.sizeof(MS)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.at / 2 ** 30


def leer_audio(ruta):
    """Audio crudo 16 kHz mono float32. first_pts=0: si el audio empieza mas tarde que la imagen, ese hueco se conserva
    (sin el, los subtitulos salen adelantados)."""
    return subprocess.run(["ffmpeg", "-loglevel", "error", "-i", ruta, "-vn", "-ac", "1", "-af", "aresample=16000:async=1:first_pts=0",
                           "-f", "f32le", "-"], capture_output=True).stdout


def transcribir(archivos, idioma, modelo):
    import glob
    for d in glob.glob(os.path.join(sys.prefix, "Lib", "site-packages", "nvidia", "*", "bin")) if os.name == "nt" else []:
        os.add_dll_directory(d)
        os.environ["PATH"] = d + os.pathsep + os.environ["PATH"]
    import numpy as np
    from faster_whisper import WhisperModel
    audios = {}
    for f in archivos:  # audio por FFmpeg: PyAV falla con algunas versiones (ver destilador_video)
        audios[f] = np.frombuffer(leer_audio(f), dtype=np.float32)
    error = None
    for disp, tipo in (("cuda", "int8_float16"), ("cpu", "int8")):
        try:
            m = WhisperModel(modelo, device=disp, compute_type=tipo, local_files_only=True)
            fuera = {}
            for f, a in audios.items():
                fuera[f] = []
                if not a.size:
                    continue
                segs, _ = m.transcribe(a, language=idioma, vad_filter=True, beam_size=5, word_timestamps=True,
                                       condition_on_previous_text=False,
                                       initial_prompt=PISTA_ES if idioma == "es" else None)
                for s in segs:
                    if s.no_speech_prob > 0.6 or s.avg_logprob < -1.0:
                        continue  # ruido que Whisper convierte en palabras
                    fuera[f] += [{"ini": round(w.start, 2), "fin": round(w.end, 2), "texto": w.word.strip()} for w in s.words]
            return fuera
        except Exception as e:  # sin GPU / sin DLL -> CPU
            error = e
    raise RuntimeError("Whisper no pudo transcribir: %s" % error)


def main():
    ap = argparse.ArgumentParser(prog="transcribir_palabras")
    ap.add_argument("salida"), ap.add_argument("archivos", nargs="+")
    ap.add_argument("--idioma", default="es"), ap.add_argument("--modelo", default="small")
    x = ap.parse_args()
    if os.path.normcase(os.path.abspath(sys.executable)) != os.path.normcase(os.path.abspath(ENV_PY)):
        if not os.path.exists(ENV_PY):
            print("FALTA el entorno de Whisper: ejecuta herramientas/video/destilador_video/instalar.py (con OK del usuario)")
            return 2
        libre = ram_libre_gb()
        if libre < RAM_MIN_GB:
            print("POCA RAM: %.1f GB libres y hacen falta %.0f para Whisper. Cierra programas y repite." % (libre, RAM_MIN_GB))
            return 3
        entorno = dict(os.environ)
        if sys.platform.startswith("linux"):  # librerias CUDA de los paquetes nvidia-*: hay que decirlo antes de arrancar
            import glob
            libs = glob.glob(os.path.join(ENV, "lib", "python3*", "site-packages", "nvidia", "*", "lib"))
            entorno["LD_LIBRARY_PATH"] = os.pathsep.join(libs + [entorno.get("LD_LIBRARY_PATH", "")]).strip(os.pathsep)
        return subprocess.call([ENV_PY, "-I", os.path.abspath(__file__)] + sys.argv[1:], env=entorno)
    datos = transcribir(x.archivos, None if x.idioma == "auto" else x.idioma, x.modelo)
    with open(x.salida, "w", encoding="utf-8") as fh:
        json.dump(datos, fh, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
