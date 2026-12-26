"""
Tests del freno de lecturas obligatorias por tema (nova_lecturas.py + lecturas_obligatorias.json).
Aisla NOVA_HOME y ESTADO en una carpeta temporal para no tocar el estado real de Nova.
Ejecutar: & $env:NOVA_PYTHON "$env:USERPROFILE\\.gemini\\nova_core\\test_lecturas_obligatorias.py"
"""

from __future__ import annotations

import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"  # 13/12: las pruebas no ensucian telemetria_hooks.jsonl
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import nova_lecturas as nl  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="t_lecturas_"))
nl.NOVA_HOME = TMP
nl.ESTADO = TMP / ".nova_hooks_estado.json"

GUIAS_TEST = [
    r"antigravity\herramientas\diseno\METODO_DISENADOR.md",
    r"antigravity\herramientas\diseno\GUIA_VER_REFERENCIAS.md",
    r"antigravity\almacen\diseno\gusto_usuario.md",
    r"antigravity\herramientas\carriles\carril_edicion.md",
    r"antigravity\herramientas\video\edicion\LEEME.md",
    r"antigravity\herramientas\diseno\GUIA_FLOW.md",
    r"antigravity\herramientas\diseno\GUIA_PANELES.md",
    r"antigravity\herramientas\produccion\PRODUCCION.md",
]

GUIAS_TEST = [str(Path(*g.split("\\"))) for g in GUIAS_TEST]

for rel in GUIAS_TEST:
    p = TMP / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(f"linea {i}" for i in range(1, 31)) + "\n", encoding="utf-8")

res: list[bool] = []
_n = [0]


def conv() -> str:
    _n[0] += 1
    return f"prueba-lecturas-{_n[0]}"


def check(nombre: str, cond: bool) -> None:
    res.append(cond)
    print(("OK  " if cond else "FALLA  ") + nombre)


def gpath(rel: str) -> str:
    return str(TMP / rel)


# 1. Tema web_diseno activado -> bloquea edicion de .html
c1 = conv()
av1 = nl.aviso_turno(c1, "Hazme una landing web para mi cafeteria")
check("aviso_turno devuelve 1 linea corta al activar web_diseno",
      bool(av1) and "\n" not in av1 and "METODO_DISENADOR.md" in av1)
check("aviso_turno no repite si siguen las mismas guias pendientes",
      nl.aviso_turno(c1, "sigue con la web") == "")

tema, mot = nl.comprobar_freno(c1, "edit_file", {"Path": str(TMP / "proyecto" / "index.html")})
check("tema web_diseno activado bloquea edicion de .html",
      tema == "web_diseno" and "Antes de seguir, lee estas guías enteras:" in mot
      and "El freno se suelta solo cuando las hayas leído." in mot)

# 2. Leer un .md nunca se bloquea (ni editar un .md)
t_leer, m_leer = nl.comprobar_freno(c1, "read_file", {"Path": gpath(GUIAS_TEST[0])})
check("leer una guia .md nunca se bloquea", t_leer == "" and m_leer == "")
t_edmd, m_edmd = nl.comprobar_freno(c1, "edit_file", {"Path": str(TMP / "proyecto" / "README.md")})
check("editar un .md nunca se bloquea", t_edmd == "" and m_edmd == "")

# 3. Tras leer las 3 guias enteras -> deja pasar
for rel in GUIAS_TEST[:3]:
    ok_reg = nl.registrar_lectura(c1, "read_file", {"Path": gpath(rel)})
    check(f"registra lectura completa de {Path(rel).name}", ok_reg)

tema, mot = nl.comprobar_freno(c1, "edit_file", {"Path": str(TMP / "proyecto" / "index.html")})
check("tras leer las 3 guias enteras permite editar .html", tema == "" and mot == "")
check("aviso_turno calla cuando ya estan todas leidas",
      nl.aviso_turno(c1, "seguimos con la web") == "")

# 4. Lectura parcial por rango -> sigue bloqueado; al completar rangos -> deja pasar
c2 = conv()
nl.aviso_turno(c2, "Disena una pagina web", carriles=["web"])
nl.registrar_lectura(c2, "read_file", {"Path": gpath(GUIAS_TEST[0]), "StartLine": 1, "EndLine": 10})
nl.registrar_lectura(c2, "read_file", {"Path": gpath(GUIAS_TEST[1])})
nl.registrar_lectura(c2, "read_file", {"Path": gpath(GUIAS_TEST[2])})

tema, mot = nl.comprobar_freno(c2, "write_file", {"Path": str(TMP / "p" / "styles.css")})
check("lectura parcial por rango (1-10 de 30) sigue bloqueando",
      tema == "web_diseno" and "METODO_DISENADOR.md" in mot and "gusto_usuario.md" not in mot)

nl.registrar_lectura(c2, "read_file", {"Path": gpath(GUIAS_TEST[0]), "StartLine": 11, "EndLine": 30})
tema, mot = nl.comprobar_freno(c2, "write_file", {"Path": str(TMP / "p" / "styles.css")})
check("completar rangos (1-10 + 11-30) suelta el freno", tema == "" and mot == "")

# 5. Guia modificada despues de leerla -> bloquea otra vez
p_mod = TMP / GUIAS_TEST[2]
nuevo_t = p_mod.stat().st_mtime + 10.0
p_mod.write_text(p_mod.read_text(encoding="utf-8") + "linea extra\n", encoding="utf-8")
os.utime(p_mod, (nuevo_t, nuevo_t))

tema, mot = nl.comprobar_freno(c2, "edit_file", {"Path": str(TMP / "p" / "app.js")})
check("guia modificada despues de leerla vuelve a bloquear",
      tema == "web_diseno" and "gusto_usuario.md" in mot)

nl.registrar_lectura(c2, "view_file", {"AbsolutePath": str(p_mod)})
tema, mot = nl.comprobar_freno(c2, "edit_file", {"Path": str(TMP / "p" / "app.js")})
check("releer la guia modificada con view_file vuelve a soltar el freno", tema == "" and mot == "")

# 6. Mensaje sin tema -> no hace nada
c3 = conv()
check("mensaje sin tema no inyecta aviso", nl.aviso_turno(c3, "Hola, dime que hora es") == "")
tema, mot = nl.comprobar_freno(c3, "edit_file", {"Path": str(TMP / "otro" / "index.html")})
check("mensaje sin tema no bloquea editar .html", tema == "" and mot == "")

# 7. Tema video_edicion bloquea ejecutar nivel1_basico.py hasta leer las 2 guias
c4 = conv()
av4 = nl.aviso_turno(c4, "Hazme el montaje del reel con subtitulos")
check("tema video_edicion avisa sus 2 guias",
      "carril_edicion.md" in av4 and "LEEME.md" in av4)

cmd_vid = r'& $env:NOVA_PYTHON "$env:USERPROFILE\.gemini\antigravity\herramientas\video\edicion\nivel1_basico.py" clip.mp4'
tema, mot = nl.comprobar_freno(c4, "run_command", {"CommandLine": cmd_vid})
check("tema video bloquea ejecutar nivel1_basico.py antes de leer las 2 guias",
      tema == "video_edicion" and "carril_edicion.md" in mot and "LEEME.md" in mot)

nl.registrar_lectura(c4, "read_file", {"Path": gpath(GUIAS_TEST[3])})
tema, mot = nl.comprobar_freno(c4, "run_command", {"CommandLine": cmd_vid})
check("con solo 1 de 2 guias de video leida sigue bloqueado",
      tema == "video_edicion" and "LEEME.md" in mot and "carril_edicion.md" not in mot)

nl.registrar_lectura(c4, "read_file", {"Path": gpath(GUIAS_TEST[4])})
tema, mot = nl.comprobar_freno(c4, "run_command", {"CommandLine": cmd_vid})
check("tras leer las 2 guias de video deja ejecutar nivel1_basico.py", tema == "" and mot == "")

# 8. Tema flow bloquea flow_descargas.py hasta leer GUIA_FLOW.md
c5 = conv()
cmd_flow = r'& $env:NOVA_PYTHON "$env:USERPROFILE\.gemini\antigravity\herramientas\diseno\flow_descargas.py"'
tema, mot = nl.comprobar_freno(c5, "run_command", {"CommandLine": cmd_flow})
check("ejecutar flow_descargas.py activa tema flow y bloquea sin leer GUIA_FLOW.md",
      tema == "flow" and "GUIA_FLOW.md" in mot)

nl.registrar_lectura(c5, "read_file", {"Path": gpath(GUIAS_TEST[5])})
tema, mot = nl.comprobar_freno(c5, "run_command", {"CommandLine": cmd_flow})
check("tras leer GUIA_FLOW.md deja ejecutar flow_descargas.py", tema == "" and mot == "")

# 9. Tema paneles bloquea edicion de .py/.html hasta leer GUIA_PANELES.md (y no salta con paneles solares)
c6 = conv()
av6 = nl.aviso_turno(c6, "Hazme un dashboard de ventas en Flet")
check("tema paneles avisa GUIA_PANELES.md", "GUIA_PANELES.md" in av6)

tema, mot = nl.comprobar_freno(c6, "edit_file", {"Path": str(TMP / "panel" / "app.py")})
check("tema paneles bloquea editar app.py antes de leer GUIA_PANELES.md",
      tema == "paneles" and "GUIA_PANELES.md" in mot)

nl.registrar_lectura(c6, "read_file", {"Path": gpath(GUIAS_TEST[6])})
tema, mot = nl.comprobar_freno(c6, "edit_file", {"Path": str(TMP / "panel" / "app.py")})
check("tras leer GUIA_PANELES.md deja editar app.py", tema == "" and mot == "")

c7 = conv()
check("paneles solares no activa tema paneles",
      nl.aviso_turno(c7, "Hazme un presupuesto de paneles solares") == "")

# 10. Tema produccion (16/12, kit de produccion): desplegar, publicar, release, tienda, caidas, incidentes, backups,
# restaurar, servidores y hosting. Palabras afinadas: "producto", "produccion de video", "tienda online"... NO cuentan.
SI_PROD = ["despliega la web de Cerca", "sube esto a produccion", "subelo a producción", "haz el release 1.2",
           "publica la app en Google Play", "súbela a la Play Store", "se ha caído el servidor", "la web está caída",
           "la API se ha caido", "tenemos un incidente", "haz un backup de la BD", "comprueba las copias de seguridad",
           "restaura la copia de anoche", "el hosting de Plesk va lento", "configura el VPS",
           "el certificado SSL caduca", "súbelo al servidor", "publica la nueva versión", "haz el deploy",
           "necesito el postmortem", "esto ya esta en producción"]
NO_PROD = ["hazme la ficha de producto", "mejora la producción del vídeo", "monta una tienda online de ropa",
           "arranca el servidor local", "haz una copia del archivo", "publica un post en Instagram",
           "restaura la ventana", "se ha caído la foto del fondo", "mira este producto", "el productor quiere cambios",
           "levanta el servidor de desarrollo", "hazme una landing para una panadería", "los productos de la tienda"]
for frase in SI_PROD:
    check(f"produccion SI: {frase}", "produccion" in nl.detectar_temas(mensaje=frase))
for frase in NO_PROD:
    check(f"produccion NO: {frase}", "produccion" not in nl.detectar_temas(mensaje=frase))
check("produccion por comando nova_produccion.py",
      "produccion" in nl.detectar_temas(comando=r'& python "C:\x\nova_core\nova_produccion.py" salud --url http://x'))

c8 = conv()
av8 = nl.aviso_turno(c8, "Sube la API de Cerca a produccion")
check("tema produccion avisa PRODUCCION.md", "PRODUCCION.md" in av8)
tema, mot = nl.comprobar_freno(c8, "edit_file", {"Path": str(TMP / "cerca" / "app.py")})
# 22/12: una palabra del chat ya no bloquea un archivo que no es del tema (app.py no es de produccion)
check("tema produccion NO bloquea editar app.py (solo sugiere)", tema == "" and mot == "")
tema, mot = nl.comprobar_freno(c8, "edit_file", {"Path": str(TMP / "cerca" / "produccion.json")})
check("tema produccion SI bloquea editar su produccion.json sin leer la guia",
      tema == "produccion" and "PRODUCCION.md" in mot)
nl.registrar_lectura(c8, "read_file", {"Path": gpath(GUIAS_TEST[7])})
tema, mot = nl.comprobar_freno(c8, "edit_file", {"Path": str(TMP / "cerca" / "app.py")})
check("tras leer PRODUCCION.md deja editar app.py", tema == "" and mot == "")

print(f"{sum(res)}/{len(res)}")
sys.exit(0 if all(res) else 1)
