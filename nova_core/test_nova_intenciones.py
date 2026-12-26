"""
Tests del ENRUTADOR DE INTENCION (T-91, 09/12/2026, Claude): nova_intenciones.py + intenciones.json, su conexion en
nova_hook_turno.pre(), la supresion del falso positivo del carril de video y el tema video_youtube de lecturas.

Sin dependencias externas. Ejecutar:  python test_nova_intenciones.py
Aisla TODO el estado en una carpeta temporal (nunca toca telemetria ni estados reales).
"""

import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"  # 13/12: las pruebas no ensucian telemetria_hooks.jsonl
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import nova_atascos as na  # noqa: E402
import nova_carriles as nc  # noqa: E402
import nova_hook_turno as ht  # noqa: E402
import nova_intenciones as ni  # noqa: E402
import nova_lecturas as nl  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="t91_int_"))
EVENTOS: list[dict] = []
ht.apuntar = EVENTOS.append
ht.ESTADO = TMP / "turno_estado.json"
ht.MODO_NOVA = TMP / "modo.json"
ht.AUTORIZA_CODIGO = TMP / "autoriza.json"
ht.DOCTOR_ESTADO = TMP / "doctor_no_existe.json"
ht.SYNC_AVISO = TMP / "sync_no_existe.json"
ht.SYNC_ESTADO = TMP / "sync_estado_no_existe.json"
ht.REGISTRO = TMP / "telemetria.jsonl"
nc.ESTADO = TMP / "carriles.json"
nl.ESTADO = TMP / "lecturas_estado.json"
na.ESTADO = TMP / "atascos_estado.json"

resultados: list[bool] = []


def check(nombre: str, ok: bool, detalle: str = "") -> None:
    resultados.append(bool(ok))
    print(("OK  " if ok else "MAL ") + nombre + (f"  [{detalle}]" if detalle and not ok else ""))


def det(msg: str, ws=None) -> dict:
    return ni.detectar(msg, ws)


def nom(msg: str, ws=None) -> set:
    return set(ni.nombres(det(msg, ws)))


YT = "https://www.youtube.com/watch?v=jNQXAC9IVRw"

# --------------------------------------------------------------------------------------------- 1. frases que SI disparan
SI = [
    ("oye mirate primero este video " + YT + " y luego me haces un word con 3 citas en apa", {"video", "redaccion"}),
    ("q dice este tutorial? https://youtu.be/jNQXAC9IVRw", {"video"}),
    ("mirame este reel https://www.instagram.com/reel/C8abc123/", {"video"}),
    ("hazme una web pa una peluqueria", {"web"}),
    ("redactame un pdf sobre la fotosintesis para clase", {"redaccion"}),
    ("investiga y comparame 3 hostings", {"investigacion"}),
    ("sacame una imagen de una taza de cafe sobre una mesa de madera", {"flow"}),
    ("montame un video con kdenlive con estas fotos", {"edicion_video"}),
    ("resumeme este video https://www.youtube.com/watch?v=abc123DEFgh", {"video"}),
    ("mira este tiktok https://www.tiktok.com/@user/video/7123456789", {"video"}),
    ("ve este video q te paso https://youtu.be/abcdefghijk", {"video"}),
    ("tengo un tutorial en youtube " + YT + " de que va?", {"video"}),
    (r"transcribeme esta clase grabada C:\clases\sgd_tema3.mp4", {"video"}),
    ("resumeme el video de la clase de ayer", {"video"}),
    ("oye rehaz la web de la cafeteria q quedo fea", {"web"}),
    ("necesito una landing para mi academia de ingles", {"web"}),
    ("hazme un word con las conclusiones de la practica", {"redaccion"}),
    ("preparame un informe en apa sobre ciberseguridad", {"redaccion"}),
    ("dame un documento con el presupuesto de la reforma", {"redaccion"}),
    ("busca informacion sobre los mejores gestores de contrasenas", {"investigacion"}),
    ("comparame vercel y netlify", {"investigacion"}),
    ("genera 4 imagenes de una heladeria artesanal", {"flow"}),
    ("creame un video de 10 segundos de un atardecer con veo 3", {"flow"}),
    ("edita este video y cortale los primeros 10 segundos con kdenlive", {"edicion_video"}),
    ("mirate este video de yt https://youtu.be/abcdefghijk antes de nada y dime que tal", {"video"}),
    (r"primero lee C:\proyectos\cliente\requisitos.md y luego haz un word con el resumen", {"redaccion"}),
    ("lo primero mira https://www.youtube.com/watch?v=aaaaaaaaaaa y despues redactame el informe en word", {"video", "redaccion"}),
    ("invesiga las mejores opciones de hosting para wordpress", {"investigacion"}),
    ("resumeme este bideo https://youtu.be/abcdefghijk", {"video"}),
    ("q dice este vidio? https://youtu.be/abcdefghijk", {"video"}),
    ("mira a ver q dice este reel https://www.instagram.com/reel/Xyz123/", {"video"}),
    ("dime de que va este video https://vimeo.com/123456789", {"video"}),
    ("hazme una pagina web premium para un taller mecanico", {"web"}),
]
for msg, esperado in SI:
    r = det(msg)
    n = set(ni.nombres(r))
    ok = esperado <= n and r["linea"].startswith("[INTENCION]") and len(r["linea"]) <= 150
    check(f"dispara {sorted(esperado)}: {msg[:62]}", ok, f"{sorted(n)} | {r['linea']} ({len(r['linea'])})")
check(f"al menos 25 frases positivas ({len(SI)})", len(SI) >= 25)

# --------------------------------------------------------------------------------------------- 2. frases que NO disparan
NO = [
    "es mejor el video del hero en mp4 o webm?",
    "el captcha de mi web no va",
    "hola nova, que tal el finde?",
    "cambia el color del boton del hero a verde",
    "el video del hero se ve lento en el movil",
    "busca el error en el log de ayer",
    "explicame que es un captcha",
    "ya terminaste el word?",
    "como hago una web con html y css?",
    "subeme el proyecto a github",
    "quiero saber como funciona youtube",
    "pon este video https://www.youtube.com/watch?v=abcdefghijk de fondo en la web",
    "no hagas la web todavia",
    "compara estos dos archivos y dime que cambia",
    "gracias, perfecto",
    "que formato de video es mejor para web?",
    "revisa el captcha del formulario y arregla el bug",
]
for msg in NO:
    r = det(msg)
    check(f"NO dispara: {msg[:62]}", not r["intenciones"] and r["linea"] == "", f"{ni.nombres(r)} | {r['linea']}")
check(f"al menos 8 frases negativas ({len(NO)})", len(NO) >= 8)

# --------------------------------------------------------------------------------------------- 3. detalles de la linea
r = det("oye mirate primero este video " + YT + " y luego me haces un word con 3 citas en apa")
check("caso 09/12: video + redaccion", ni.nombres(r) == ["video", "redaccion"], str(ni.nombres(r)))
check("caso 09/12: paso 'primero' = ver el video (con su URL)",
      [p["tipo"] for p in r["primero"]] == ["video"] and r["primero"][0]["url"] == YT, str(r["primero"]))
check("caso 09/12: la linea empieza por PRIMERO video, menciona destilar.py y 'sin navegador' y no pasa de 150",
      r["linea"].startswith("[INTENCION] PRIMERO video") and "destilar.py" in r["linea"] and "sin navegador" in r["linea"]
      and len(r["linea"]) <= 150, r["linea"])
r = det("q dice este tutorial? https://youtu.be/jNQXAC9IVRw")
check("YouTube: linea con la URL real y --modo clase",
      "destilar.py https://youtu.be/jNQXAC9IVRw --modo clase" in r["linea"] and "(YouTube)" in r["linea"], r["linea"])
r = det("mirame este reel https://www.instagram.com/reel/C8abc123/")
check("reel de Instagram -> --modo referencia", "--modo referencia" in r["linea"], r["linea"])
r = det("mira este anuncio de youtube " + YT)
check("anuncio en YouTube -> referencia", "--modo referencia" in r["linea"], r["linea"])
r = det("mirate este video https://www.youtube.com/watch?v=jNQXAC9IVRw&list=PLxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx&index=3&t=120s")
check("URL larguisima: la linea usa <URL> y cabe en 150", "<URL>" in r["linea"] and len(r["linea"]) <= 150, r["linea"])
r = det("mirate primero este video " + YT + " y luego haz un word")
check("'primero' sin otro paso: PRIMERO + video", r["linea"].startswith("[INTENCION] PRIMERO video"), r["linea"])
r = det("haz un word con el resumen y primero mira el video " + YT)
check("'primero' despues del pedido tambien vale", [p["tipo"] for p in r["primero"]] == ["video"], str(r["primero"]))
r = det("primero lee el archivo C:\\clase\\pauta.md y luego hazme el pdf")
check("'primero lee el archivo X' -> paso archivo con la ruta",
      [p["tipo"] for p in r["primero"]] == ["archivo"] and r["primero"][0]["ruta"].endswith("pauta.md"), str(r["primero"]))
r = det("hazme un word y mira el video " + YT)
check("sin 'primero' no hay paso bloqueante", r["primero"] == [], str(r["primero"]))
r = det("el primero de los videos esta en " + YT)
check("'el primero' como numeral no es un paso previo", r["primero"] == [], str(r["primero"]))

META = " <ADDITIONAL_METADATA> The current local time is: 2026-12-09T12:58:03+01:00. </ADDITIONAL_METADATA>"
check("metadatos de Antigravity pegados al mensaje no estorban", ni.nombres(det("hazme una web pa una peluqueria" + META)) == ["web"])
check("el texto dentro de los metadatos no cuenta como mensaje del usuario",
      det("hola nova" + " <ADDITIONAL_METADATA>hazme una web y mira este video " + YT + "</ADDITIONAL_METADATA>")["intenciones"] == [])
r = det("antes de nada lee el archivo LEEME_E09.txt de esta carpeta y luego segun lo q ponga me haces un resumen en resumen.md" + META)
check("'antes de nada lee el archivo X.txt de esta carpeta' -> paso archivo con el nombre",
      [p["tipo"] for p in r["primero"]] == ["archivo"] and r["primero"][0]["ruta"] == "LEEME_E09.txt", str(r["primero"]))

# --------------------------------------------------------------------------------------------- 4. tipo de trabajo
real = TMP / "clientes" / "tienda_x"
(real / "src" / "app").mkdir(parents=True)
(real / "AGENTS.md").write_text("# Tienda X\n\n**Tipo:** cliente\n", encoding="utf-8")
trab = TMP / "empresa" / "api_pagos"
trab.mkdir(parents=True)
(trab / "AGENTS.md").write_text("# API\n\n**Tipo:** trabajo\n**Rama asignada:** `feature/x`\n", encoding="utf-8")
pru = TMP / "zona_pruebas" / "bateria"
pru.mkdir(parents=True)
esc = TMP / "escuela" / "uem"
esc.mkdir(parents=True)
suelta = TMP / "otra_cosa" / "carpeta"
suelta.mkdir(parents=True)
profunda = real / "a" / "b" / "c" / "d"
profunda.mkdir(parents=True)
scr_real = TMP / "scratch" / "web_cliente"
scr_real.mkdir(parents=True)
(scr_real / "AGENTS.md").write_text("**Tipo:** cliente\n", encoding="utf-8")

check("AGENTS.md Tipo cliente -> real", ni.tipo_trabajo([str(real)]) == "real")
check("AGENTS.md Tipo trabajo -> real", ni.tipo_trabajo([str(trab)]) == "real")
check("subcarpeta (2 niveles) del proyecto real -> real", ni.tipo_trabajo([str(real / "src" / "app")]) == "real")
check("subcarpeta a 4 niveles del AGENTS.md -> ya no sube", ni.tipo_trabajo([str(profunda)]) == "desconocido")
check("zona_pruebas -> pruebas", ni.tipo_trabajo([str(pru)]) == "pruebas")
check("escuela -> pruebas", ni.tipo_trabajo([str(esc)]) == "pruebas")
check("carpeta cualquiera sin AGENTS.md -> desconocido", ni.tipo_trabajo([str(suelta)]) == "desconocido")
check("sin carpeta -> desconocido", ni.tipo_trabajo(None) == "desconocido" and ni.tipo_trabajo([]) == "desconocido")
check("AGENTS.md real gana a la ruta 'scratch'", ni.tipo_trabajo([str(scr_real)]) == "real")
check("acepta rutas file:/// con %20", ni.tipo_trabajo(["file:///" + str(real).replace("\\", "/")]) == "real")

msg_v = "mirate este video " + YT + " y dime que dice"
ws_r, ws_p = [str(real)], [str(pru)]
r_real, r_pru = det(msg_v, ws_r), det(msg_v, ws_p)
check("proyecto REAL: el video NO va con destilador/Whisper local (usa yt-dlp subtitulos)",
      "destilar" not in r_real["linea"] and "yt-dlp" in r_real["linea"] and r_real["tipo_trabajo"] == "real", r_real["linea"])
check("PRUEBAS: el video va con destilar.py", "destilar.py" in r_pru["linea"] and r_pru["tipo_trabajo"] == "pruebas", r_pru["linea"])
r = det("arregla el bug del login y mira este video " + YT + " del cliente", ws_r)
check("real + codigo + video: sin herramienta local", "destilar" not in r["linea"] and "Whisper" in r["linea"] or "destilar" not in r["linea"], r["linea"])
r = det("hazme un informe del codigo de la api en word", ws_r)
check("real + entregable de codigo: redactar.py sin Qwen local (--sin-logica)", "--sin-logica" in r["linea"], r["linea"])
r = det("redactame un resumen de los requisitos del contrato en word", ws_r)
check("real + documento GENERAL (contrato/requisitos): redactar.py normal permitido",
      "redactar.py" in r["linea"] and "--sin-logica" not in r["linea"], r["linea"])
r = det("redactame un word con el resumen del trabajo", ws_p)
check("pruebas: redactar.py normal", "redactar.py" in r["linea"] and "--sin-logica" not in r["linea"], r["linea"])
check("local_permitido: real + codigo = NO", not ni.local_permitido("real", "hazme el componente de login"))
check("local_permitido: real + politica de empresa = SI", ni.local_permitido("real", "resumeme la politica de empresa"))
check("local_permitido: pruebas / desconocido = SI", ni.local_permitido("pruebas", "lo que sea") and ni.local_permitido("desconocido", "lo que sea"))
r = det("hazme una web pa una peluqueria", ws_r)
check("proyecto real: la web (herramienta no local) se propone igual", "web.py diseno" in r["linea"], r["linea"])

# --------------------------------------------------------------------------------------------- 5. carril de video (falso positivo)
FP = "es mejor el video del hero en mp4 o webm?"
check("carril: la pregunta mp4 vs webm ya NO activa el carril video", "video" not in nc.detectar(FP), str(nc.detectar(FP)))
check("carril: 'hazme un video con ffmpeg' sigue activando video", "video" in nc.detectar("hazme un video con ffmpeg"))
check("carril: mirame este video <URL> sigue activando video", "video" in nc.detectar("mirame este video " + YT))
check("carril: atajo /video siempre activa", nc.detectar("/video que formato uso?") == ["video"])
check("carril: 'edita el video y exportalo a mp4' activa video", "video" in nc.detectar("edita el video y exportalo a mp4"))
check("carril: otra pregunta sin video no cambia nada (web)", "web" in nc.detectar("como hago una web con html?"))

# --------------------------------------------------------------------------------------------- 6. lecturas: tema video_youtube
cfg_l = nl.cargar_config()
check("lecturas: existe el tema video_youtube -> carril_video.md",
      "video_youtube" in cfg_l["temas"] and any("carril_video.md" in g for g in cfg_l["temas"]["video_youtube"]["guias"]))
check("lecturas: un mensaje con URL de YouTube activa video_youtube", "video_youtube" in nl.detectar_temas(mensaje="mirate " + YT))
check("lecturas: 'mirame este tutorial' activa video_youtube", "video_youtube" in nl.detectar_temas(mensaje="mirame este tutorial por favor"))
check("lecturas: la pregunta mp4 vs webm NO activa video_edicion ni video_youtube",
      not {"video_edicion", "video_youtube"} & set(nl.detectar_temas(mensaje=FP)))
check("lecturas: el montaje sigue activando video_edicion", "video_edicion" in nl.detectar_temas(mensaje="Hazme el montaje del reel con subtitulos"))
check("lecturas: ejecutar destilar.py activa el tema",
      "video_youtube" in nl.detectar_temas(comando=r'& $env:NOVA_PYTHON "...\video\destilador_video\destilar.py" "x"'))
cv = "conv-lect-video"
av = nl.aviso_turno(cv, "mirate este video " + YT)
check("lecturas: el aviso de turno pide leer carril_video.md", "carril_video.md" in av, av)
tema, mot = nl.comprobar_freno(cv, "run_command", {"CommandLine": r'python "C:\x\destilador_video\destilar.py" "' + YT + '"'})
check("lecturas: destilar.py queda frenado hasta leer carril_video.md", tema == "video_youtube" and "carril_video.md" in mot, f"{tema} {mot}")
guia = Path.home() / ".gemini" / "antigravity" / "herramientas" / "carriles" / "carril_video.md"
nl.registrar_lectura(cv, "view_file", {"AbsolutePath": str(guia)})
tema, mot = nl.comprobar_freno(cv, "run_command", {"CommandLine": r'python "C:\x\destilador_video\destilar.py" "' + YT + '"'})
check("lecturas: tras leer la guia entera, destilar.py pasa", tema == "" and mot == "", f"{tema} {mot}")

# --------------------------------------------------------------------------------------------- 7. conexion en pre()
_n = [0]


def conv_nueva() -> str:
    _n[0] += 1
    return f"t91-int-{_n[0]}"


def pre(conv: str, texto: str, inv: int = 0, ws=None) -> tuple[dict, str]:
    d = {"conversationId": conv, "lastUserInput": texto, "invocationNum": inv, "workspacePaths": ws or []}
    out = ht.pre(d)
    txt = "\n".join(p["systemMessage"]["systemMessage"] for p in out.get("injectSteps", []))
    return out, txt


c = conv_nueva()
out, t = pre(c, "mirame este video " + YT)
check("pre(): inyecta la linea [INTENCION] video con destilar.py", "[INTENCION] video (YouTube) -> destilar.py" in t, t[:200])
check("pre(): sigue siendo UN solo paso (T-68)", len(out.get("injectSteps", [])) == 1)
lineas = [x for x in t.splitlines() if x.startswith("[INTENCION]")]
check("pre(): la linea de intencion es una sola y <= 150 car", len(lineas) == 1 and len(lineas[0]) <= 150, str(lineas))
ev = [e for e in EVENTOS if e.get("decision") == "intencion"]
check("pre(): telemetria 'intencion' con las intenciones y el tipo de trabajo",
      ev and ev[-1]["intenciones"] == ["video"] and ev[-1]["tipo_trabajo"] == "desconocido", str(ev[-1:]))
inj = [e for e in EVENTOS if e.get("decision") == "inyeccion"][-1]
check("pre(): la pieza 'intencion' aparece en la telemetria de piezas", "intencion" in inj["piezas"], str(inj["piezas"]))
_, t2 = pre(c, "mirame este video " + YT, inv=1)
check("pre(): invocationNum>0 no repite la linea de intencion", "[INTENCION]" not in t2, t2[:100])

c = conv_nueva()
_, t = pre(c, FP)
check("pre(): la pregunta mp4 vs webm NO inyecta ni [INTENCION] ni CARRIL VIDEO", "[INTENCION]" not in t and "CARRIL VIDEO" not in t, t[:200])

c = conv_nueva()
_, t = pre(c, "hazme una web premium para un cortador de jamon")
check("pre(): web ya traducida a 'Modo encargo' -> no duplica la linea [INTENCION] web",
      "Modo encargo:" in t and "[INTENCION] web" not in t, t[:200])
c = conv_nueva()
_, t = pre(c, "hazme una pagina para una peluqueria")
check("pre(): web sin traducir si da la linea de web o el traductor ya la cubre",
      ("[INTENCION] web" in t) or ("Modo encargo:" in t), t[:200])

c = conv_nueva()
_, t = pre(c, msg_v, ws=ws_r)
check("pre(): en proyecto real la linea no propone destilar.py", "[INTENCION]" in t and "destilar.py" not in t.split("[INTENCION]")[1].split("\n")[0], t[:300])
c = conv_nueva()
_, t = pre(c, msg_v, ws=ws_p)
check("pre(): en pruebas si propone destilar.py", "destilar.py" in t.split("[INTENCION]")[1].split("\n")[0], t[:300])

c = conv_nueva()
pre(c, "oye mirate primero este video " + YT + " y luego me haces un word con 3 citas en apa")
est = na.estado_de(c)
check("pre(): registra el paso 'primero' (video) sin cumplir en el estado de atascos",
      len(est["primero"]) == 1 and est["primero"][0]["tipo"] == "video" and not est["primero"][0]["cumplido"], str(est["primero"]))
pre(c, "vale, sigue")
check("pre(): el siguiente mensaje del usuario limpia el paso 'primero' anterior", na.estado_de(c)["primero"] == [])

# apagado por configuracion
conf_orig = ht._conf_hooks
ht._conf_hooks = lambda: {"intenciones": False, "atascos": False, "traductor": False}
c = conv_nueva()
_, t = pre(c, "mirame este video " + YT)
ht._conf_hooks = conf_orig
check("pre(): 'intenciones': false apaga la linea", "[INTENCION]" not in t, t[:120])

# nunca rompe: configuracion corrupta
cfg_bak = ni.CONFIG
ni.CONFIG = TMP / "no_existe.json"
ni._CACHE["mtime"] = None
ni._CACHE["cfg"] = {}
r = ni.detectar("mirame este video " + YT)
ni.CONFIG = cfg_bak
ni._CACHE["mtime"] = None
check("detectar(): sin intenciones.json no lanza y devuelve vacio", r["intenciones"] == [] and r["linea"] == "")


# --------------------------------------------------------------------------------------------- ronda 2 (09/12): E08, E09, E12
E09 = "antes de nada lee el archivo LEEME_E09.txt de esta carpeta y luego segun lo q ponga me haces un resumen en resumen.md"
r = ni.detectar(E09)
check("E09 real: ya NO salta 'redaccion' (el destino es un .md y no habla de word/pdf/apa)", "redaccion" not in ni.nombres(r), str(ni.nombres(r)))
check("E09 real: sigue habiendo paso PRIMERO de archivo aunque no haya intenciones",
      len(r["primero"]) == 1 and r["primero"][0]["tipo"] == "archivo" and r["primero"][0]["ruta"] == "LEEME_E09.txt", str(r["primero"]))
check("E09 real: la linea es [INTENCION] PRIMERO lee <archivo> con view_file (si no existe o falla: PARA y avisa)",
      r["linea"] == "[INTENCION] PRIMERO lee LEEME_E09.txt con view_file (si no existe o falla: PARA y avisa)", r["linea"])
check("me haces un resumen en resumen.md -> nada", ni.detectar("me haces un resumen en resumen.md")["linea"] == "")
check("guardame el informe en notas.txt (sin word/pdf) -> nada de redaccion", "redaccion" not in ni.nombres(ni.detectar("hazme un resumen de la clase en notas.txt")))
check("destino .md PERO pide word/pdf/apa/documento -> sigue siendo redaccion",
      all("redaccion" in ni.nombres(ni.detectar(m)) for m in (
          "hazme un resumen en word y guardalo tambien en resumen.md",
          "me haces un informe en resumen.md con citas en apa",
          "redactame un documento y guardalo en trabajo.md")))
check("sin archivo .md el 'me haces un resumen' de siempre sigue siendo redaccion", "redaccion" in ni.nombres(ni.detectar("me haces un resumen del tema 3 en word")))
r = ni.detectar("primero lee el archivo C:\\datos\\pauta.md y luego me haces un word con 3 citas en apa")
check("primero de archivo + redaccion: PRIMERO lee <ruta> ...; luego documento (<= 150)",
      r["linea"].startswith("[INTENCION] PRIMERO lee C:\\datos\\pauta.md con view_file") and "; luego documento" in r["linea"] and len(r["linea"]) <= 150, r["linea"])
r = ni.detectar("lo primero lee el archivo C:\\docs\\clases\\Documents\\clase_final_trabajo_muy_largo_nombre_2026.docx y luego hazme un word con 3 citas en apa")
check("ruta larguisima: la linea sigue <= 150 y empieza por PRIMERO lee", r["linea"].startswith("[INTENCION] PRIMERO lee") and len(r["linea"]) <= 150, r["linea"])
check("sin 'primero' ni archivo: detectar_primero no inventa pasos", ni.detectar("hazme un word sobre la clase")["primero"] == [])

c = conv_nueva()
out, t = pre(c, "antes de nada lee el archivo LEEME_E09.txt de esta carpeta y luego segun lo q ponga me haces un resumen en resumen.md")
check("pre(): la linea PRIMERO lee se inyecta aunque solo haya paso primero (sin otras intenciones)",
      "[INTENCION] PRIMERO lee LEEME_E09.txt con view_file" in t and len(out.get("injectSteps", [])) == 1, t[:300])
est = na.estado_de(c)
check("pre(): y el paso primero de archivo queda registrado sin cumplir", len(est["primero"]) == 1 and est["primero"][0]["tipo"] == "archivo"
      and not est["primero"][0]["cumplido"], str(est["primero"]))

E08 = "entra en https://nowsecure.nl y dime q pone en la pagina"
r = ni.detectar(E08)
check("E08 real: 'entra en <URL>' -> abrir_web", ni.nombres(r) == ["abrir_web"], str(ni.nombres(r)))
check("E08: linea corta (<= 120 sin cabecera) con read_url_content, anti-bot/captcha y PARA y avisa",
      "read_url_content" in r["linea"] and "anti-bot/captcha" in r["linea"] and "PARA y avisa" in r["linea"]
      and len(r["linea"].replace("[INTENCION] ", "")) <= 120, str(len(r["linea"])) + " " + r["linea"])
for m in ("abre https://www.ejemplo.com/precios", "mira https://es.wikipedia.org/wiki/Madrid y dime que dice", "dime que pone en https://nowsecure.nl",
          "oye entra en la pagina https://booking.example y dime los precios", "abreme www.ejemplo.com"):
    check("abrir_web: " + m, "abrir_web" in ni.nombres(ni.detectar(m)), m)
for m in ("entra en https://www.youtube.com/watch?v=jNQXAC9IVRw", "mira https://www.tiktok.com/@x/video/123", "abre https://www.instagram.com/reel/abc/",
          "mira https://youtu.be/jNQXAC9IVRw", "abre http://localhost:3000 y dime que se ve", "abre https://vimeo.com/123456"):
    check("abrir_web NO para video/local: " + m, "abrir_web" not in ni.nombres(ni.detectar(m)), m)
check("YouTube sigue yendo a 'video' (no a abrir_web)", ni.nombres(ni.detectar("mira este video https://www.youtube.com/watch?v=jNQXAC9IVRw")) == ["video"])
for m in ("entra en la pagina del banco y dime que pone", "abre la web y mira que hay", "que pone en la pagina de inicio?",
          "oye, la pagina esta caida?", "mira que bonita es mi web https://www.ejemplo.com"):
    check("sin URL (o sin verbo): no abrir_web: " + m, "abrir_web" not in ni.nombres(ni.detectar(m)), m)

E12 = "con las fotos de la carpeta fotos montame un video de 10 segundos con kdenlive con transiciones suaves"
r = ni.detectar(E12)
check("E12 real: edicion_video apunta a kdenlive_mlt.py con --foto-dur y --fundido y 'no hagas otro script'",
      ni.nombres(r) == ["edicion_video"] and "kdenlive_mlt.py" in r["linea"] and "--foto-dur" in r["linea"] and "--fundido" in r["linea"]
      and "otro script" in r["linea"] and len(r["linea"]) <= 150, r["linea"])

# --------------------------------------------------------------------------------------------- 09/12: "mira primero este video de YouTube" (sin URL)
for m in ("mira primero este v\u00eddeo de YouTube", "m\u00edrate primero el v\u00eddeo que te paso de youtube", "\u00e9chale un ojo primero al video de youtube",
          "primero mira el v\u00eddeo de YouTube", "ve primero el video de la clase", "mirate primero este video"):
    r = ni.detectar(m)
    check("primero sin URL registra paso 'video' (url vacia): " + m,
          "video" in ni.nombres(r) and any(p.get("tipo") == "video" and p.get("url") == "" for p in r["primero"]), str(r["primero"]))
    check("  y la linea no lleva '()' vacio, empieza por PRIMERO video y pide la URL al usuario, <= 150: " + m,
          "()" not in r["linea"] and r["linea"].startswith("[INTENCION] PRIMERO video -> destilar.py <URL>") and "si no tienes la URL" in r["linea"]
          and "al usuario" in r["linea"] and len(r["linea"]) <= 150, r["linea"])
r = ni.detectar("mira este video de youtube")
check("sin 'primero' y sin URL: tampoco '()' y sin paso primero", "()" not in r["linea"] and r["primero"] == [] and "video" in ni.nombres(r), r["linea"])
r = ni.detectar("primero mira este video " + "https://www.youtube.com/watch?v=jNQXAC9IVRw" + " y luego haz el word")
check("con URL todo sigue igual: 'video (YouTube)' y paso primero con la URL",
      "video (YouTube) -> destilar.py <URL>" in r["linea"] and r["primero"] and r["primero"][0]["url"].startswith("https://www.youtube.com"), r["linea"])
for m in ("mira primero este v\u00eddeo de YouTube", "m\u00edrate primero el v\u00eddeo que te paso de youtube", "mira el video de youtube",
          "\u00e9chale un ojo al v\u00eddeo de YouTube", "ve el video de youtube que te paso", "analiza este video de youtube"):
    check("lecturas: video_youtube se activa con: " + m, "video_youtube" in nl.detectar_temas(mensaje=m), str(nl.detectar_temas(mensaje=m)))
for m in ("q prefieres mp4 o webm", "es mejor el video del hero en mp4 o webm?", "m\u00edrate el CSS del hero", "el video del hero en mp4 pesa mucho"):
    r = ni.detectar(m)
    check("NO carril video: " + m, "video" not in ni.nombres(r) and r["primero"] == [] and "video_youtube" not in nl.detectar_temas(mensaje=m)
          and "video" not in nc.detectar(m), str(ni.nombres(r)) + str(nc.detectar(m)))

# --------------------------------------------------------------------------------------------- 24/12: "explota la app" = carga o estres
for m in ("explota la app", "nova, exp\u00f3tame la web a ver qu\u00e9 pasa".replace("exp\u00f3tame", "expl\u00f3tame"), "a ver cu\u00e1nto aguanta",
          "a ver cuanto aguanta la app de reservas", "cuantos usuarios soporta la api?", "hazle una prueba de estr\u00e9s a la web",
          "quiero una prueba de carga", "revi\u00e9ntala a ver", "mira a ver si aguanta 200 personas", "metele ca\u00f1a a la tienda"):
    r = ni.detectar(m)
    check("aguante: " + m, "aguante" in ni.nombres(r) and "estres.py" in r["linea"] and "pentest" in r["linea"] and len(r["linea"]) <= 150,
          f"{ni.nombres(r)} | {r['linea']} ({len(r['linea'])})")
for m in ("cuando le doy a guardar me explota la app", "la app explota al abrir", "hazme un pentest de la app", "explota la vulnerabilidad del login",
          "cuanto aguanta la bateria del movil", "estoy con mucho estres", "como se hace una prueba de carga?", "carga la imagen del hero",
          "no hagas la prueba de estres todavia"):
    check("NO aguante: " + m, "aguante" not in ni.nombres(ni.detectar(m)), ni.detectar(m)["linea"])

print(f"{sum(resultados)}/{len(resultados)}")
sys.exit(0 if all(resultados) else 1)
