"""06/12 (Claude, auditoria de Nova con OK del usuario): regresiones de los arreglos del hook.
- tiene_codigo(): una web estatica (.html/.css) NO es codigo para la puerta de auditoria (EXT_CODIGO ya no se pisa).
- rango_acotado(): lectura por rango de archivos grandes.
- texto_freno_pago(): el texto de un .md no dispara el freno anti-pago; el codigo, la ruta y el comando si.
- ZONA_BLINDADA cubre nova_traductor.py y nova_sync.py; ya no hay copias automaticas en respaldos_nova.
Uso: <PYTHON> test_hook_auditoria_0612.py  (codigo 0 si todo OK)."""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"  # 13/12: las pruebas no ensucian telemetria_hooks.jsonl
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_hook as h  # noqa: E402

fallos = []


def comprueba(nombre, cond):
    print(("OK " if cond else "MAL"), nombre)
    if not cond:
        fallos.append(nombre)


d = Path(tempfile.mkdtemp(prefix="nova_tc_"))
(d / "index.html").write_text("<p>hola</p>", encoding="utf-8")
(d / "estilos.css").write_text("p{}", encoding="utf-8")
comprueba("web estatica (.html/.css) no es codigo", not h.tiene_codigo(d))
(d / "app.js").write_text("x=1", encoding="utf-8")
comprueba("con un .js si es codigo", h.tiene_codigo(d))
comprueba("EXT_CODIGO_AUDITORIA no incluye .html", ".html" not in h.EXT_CODIGO_AUDITORIA)
comprueba("EXT_CODIGO (limite de lineas) sigue con .html", ".html" in h.EXT_CODIGO)

comprueba("rango 1-70 vale", h.rango_acotado({"StartLine": 1, "EndLine": 70}))
comprueba("rango 1-800 vale", h.rango_acotado({"StartLine": 1, "EndLine": 800}))
comprueba("rango 1-801 no", not h.rango_acotado({"StartLine": 1, "EndLine": 801}))
comprueba("rango al reves no", not h.rango_acotado({"StartLine": 140, "EndLine": 70}))
comprueba("sin EndLine no", not h.rango_acotado({"StartLine": 1}))
comprueba("StartLine 0 no", not h.rango_acotado({"StartLine": 0, "EndLine": 10}))

md = r"C:\x\informe.md"
txt = h.texto_freno_pago(md, "", {"TargetFile": md, "CodeContent": "llama a /pase_pago"})
comprueba("texto de .md no dispara", not h.RE_FRENO_PAGO.search(txt))
py = r"C:\x\pago.py"
txt = h.texto_freno_pago(py, "", {"TargetFile": py, "CodeContent": "post('/pase_pago')"})
comprueba("codigo .py si dispara", bool(h.RE_FRENO_PAGO.search(txt)))
txt = h.texto_freno_pago("", "curl http://127.0.0.1:5005/pase_pago", {"CommandLine": "curl .../pase_pago"})
comprueba("comando si dispara", bool(h.RE_FRENO_PAGO.search(txt)))
ruta = str(Path.home() / ".gemini" / "nova_core" / ".clave_pago")
comprueba("ruta a fichero de clave si dispara", bool(h.RE_FRENO_PAGO.search(h.texto_freno_pago(ruta, "", {}))))
txt = h.texto_freno_pago(md, "", {"TargetFile": md, "Url": "http://127.0.0.1:5005/pase_pago"})
comprueba("argumento no-texto en .md si dispara", bool(h.RE_FRENO_PAGO.search(txt)))

nc = Path.home() / ".gemini" / "nova_core"
comprueba("nova_traductor.py blindado", h.es_freno(str(nc / "nova_traductor.py")))
comprueba("nova_sync.py blindado",
          h.es_freno(str(Path.home() / ".gemini" / "antigravity" / "scripts" / "nova_sync.py")))
comprueba("copia de seguridad antes de tocar algo protegido", callable(h.respaldar) and callable(h.respaldar_protegido))

# 23/12: 'auditoria' del director (0 tokens) no pide clic; encadenar otra orden sigue fuera del atajo
DIR = r'& $env:NOVA_PYTHON "C:\x\.gemini\antigravity\herramientas\director\nova_director.py" '
buena = DIR + r'auditoria "G:\nube\proyecto"'
comprueba("director auditoria pasa", h.clasificar_encargo("run_command", {"CommandLine": buena}, {}) == ("dentro", ""))
comprueba("director resumen sigue pasando", bool(h.RE_DIRECTOR_NOVA.search(DIR + r'resumen "G:\p"')))
for sep in (";", "|", "&", "&&", "||"):
    mala = f'{buena} {sep} Remove-Item "C:\\otra\\cosa.txt"'
    comprueba(f"director auditoria encadenada con {sep} no pasa", not h.RE_DIRECTOR_NOVA.search(mala)
              and h.clasificar_encargo("run_command", {"CommandLine": mala}, {})[0] != "dentro")
RM = r'Remove-Item "C:\otra\cosa.txt"'
for v in ("resumen", "auditoria"):
    base_ = DIR + v + r' "G:\nube\proyecto"'
    comprueba(f"director {v} normal pasa", h.clasificar_encargo("run_command", {"CommandLine": base_}, {}) == ("dentro", ""))
    comprueba(f"director {v} con parentesis en la carpeta pasa", bool(h.RE_DIRECTOR_NOVA.search(DIR + v + r' "G:\web (1)"')))
    for que, mala in {"salto de linea": base_ + "\n" + RM, "retorno de carro": base_ + "\r" + RM,
                      "$()": f"{base_} $({RM})", "$() entre comillas": DIR + v + r' "$(Remove-Item C:\otra\cosa.txt)"',
                      "@()": f"{base_} @({RM})", "()": f"{base_} ({RM})",
                      "$() en la ruta de python": base_.replace("$env:NOVA_PYTHON", r'"$(Remove-Item C:\otra\a)\nova_env\scripts\python.exe"')}.items():
        comprueba(f"director {v} con {que} no pasa", not h.RE_DIRECTOR_NOVA.search(mala)
                  and h.clasificar_encargo("run_command", {"CommandLine": mala}, {})[0] != "dentro")
    for red in ("> C:\\a.txt", ">C:\\a.txt", ">> C:\\a.txt", ">>C:\\a.txt", "2> C:\\a.txt", "2>C:\\a.txt", "*> C:\\a.txt", "*>C:\\a.txt",
                "2>&1", "2>$null", '> "C:\\a.txt"'):
        comprueba(f"director {v} con redireccion {red} no pasa", not h.RE_DIRECTOR_NOVA.search(f"{base_} {red}")
                  and not h.RE_DIRECTOR_NOVA.search(base_ + red))
    comprueba(f"director {v} con comilla tipografica que cierra y redirige no pasa",
              not h.RE_DIRECTOR_NOVA.search(DIR + v + ' "a\u201d > C:\\a.txt "'))
for q in '"\'':
    comprueba(f"director lanzar con > dentro de {q} pasa", h.clasificar_encargo(
        "run_command", {"CommandLine": DIR + f'lanzar "G:\\p" --idea {q}notas > 5 y a -> b{q}'}, {}) == ("dentro", ""))
comprueba("director auditoriaX no pasa", not h.RE_DIRECTOR_NOVA.search(DIR + r'auditoriaX "G:\p"'))
comprueba("director todo sigue sin pasar", not h.RE_DIRECTOR_NOVA.search(DIR + r'todo "G:\p"'))

print("71/71" if not fallos else f"FALLOS: {fallos}")
sys.exit(1 if fallos else 0)
