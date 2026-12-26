"""
Nova - Tus claves de API (Windows / macOS / Linux).
===================================================
v3.4.3 (Claude): VENTANA en vez de consola negra. Para cada servicio: enlace para conseguir la clave, campo oculto,
"Comprobar y guardar". Antes de guardar:
  1. mira que tenga el FORMATO de ese servicio (y avisa si parece de OTRO: "esto es de Groq, no de Gemini");
  2. la PRUEBA contra el servicio con una consulta que no gasta (si no hay internet, te pregunta si guardarla igual);
  3. te pide CONFIRMACION ("termina en ...a3F9, la guardo?").

- Se guardan SOLO en tu equipo: ~/.gemini/config/secrets.env (en macOS/Linux con permisos 600).
- Nova NO las ve, no las escribe y no las envia a nadie: los hooks le impiden leer o tocar ese archivo. Cuando le
  pides a Nova cambiar una clave, ella llama al bot (nova_bot.py claves) y el bot te abre ESTA ventana a ti.

    python nova_claves.py                    (ventana; sin pantalla, la consola de siempre)
    python nova_claves.py --servicio groq    (solo ese servicio)
    python nova_claves.py --consola          (consola, sin ventana)
    python nova_claves.py --estado           (que claves hay puestas, sin mostrarlas)
Al cerrar imprime que cambio (NUNCA el valor), para que Nova sepa si ya puede seguir.
"""

from __future__ import annotations

import getpass
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_comun  # noqa: E402

SECRETS = Path.home() / ".gemini" / "config" / "secrets.env"
TIMEOUT_S = 10


@dataclass(frozen=True)
class Servicio:
    clave: str            # nombre en secrets.env
    nombre: str           # lo que ve el usuario
    para: str             # para que la usa Nova
    url: str              # donde se consigue
    formato: str          # regex del valor
    pista: str            # como suele empezar (para el aviso de formato)
    prueba: str = ""      # URL de una consulta que no gasta ("" = no se puede probar gratis)
    auth: str = "bearer"  # bearer | google | raw | trello


SERVICIOS = [
    Servicio("GEMINI_API_KEY", "Gemini", "Hablar con Nova en voz alta (Nova Voz Live) y fotos con la API de Gemini",
             "https://aistudio.google.com/apikey", r"AIza[0-9A-Za-z_-]{30,}", "empieza por AIza",
             "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1", "google"),
    Servicio("GROQ_API_KEY", "Groq", "Transcribir audio rápido (Whisper)",
             "https://console.groq.com/keys", r"gsk_[A-Za-z0-9]{20,}", "empieza por gsk_",
             "https://api.groq.com/openai/v1/models"),
    Servicio("YOUTUBE_API_KEY", "YouTube", "Búsquedas en YouTube sin gastar tokens",
             "https://console.cloud.google.com/apis/library/youtube.googleapis.com", r"AIza[0-9A-Za-z_-]{30,}",
             "empieza por AIza", "https://www.googleapis.com/youtube/v3/i18nLanguages?part=snippet", "google"),
    Servicio("PEXELS_API_KEY", "Pexels", "Fotos gratis para las webs",
             "https://www.pexels.com/api/new/", r"[A-Za-z0-9]{40,64}", "son unas 56 letras y números",
             "https://api.pexels.com/v1/curated?per_page=1", "raw"),
    Servicio("TRELLO_API_KEY", "Trello (clave)", "Tableros y tarjetas de tus proyectos",
             "https://trello.com/power-ups/admin", r"[a-f0-9]{32}", "son 32 letras y números en minúscula"),
    Servicio("TRELLO_TOKEN", "Trello (token)", "Permiso para tus tableros (va con la clave de Trello)",
             "https://trello.com/power-ups/admin", r"[A-Za-z0-9]{60,80}", "suele empezar por ATTA",
             "https://api.trello.com/1/members/me?fields=username", "trello"),
    Servicio("GAMMA_API_KEY", "Gamma", "Presentaciones con Gamma",
             "https://gamma.app/settings", r"sk-gamma-[A-Za-z0-9_-]{16,}", "empieza por sk-gamma-"),
    Servicio("OPENROUTER_API_KEY", "OpenRouter", "Modelos de otras empresas por su API oficial",
             "https://openrouter.ai/keys", r"sk-or-[A-Za-z0-9-]{20,}", "empieza por sk-or-",
             "https://openrouter.ai/api/v1/key"),
    Servicio("MISTRAL_API_KEY", "Mistral", "Revisiones de código con Codestral",
             "https://console.mistral.ai/api-keys/", r"[A-Za-z0-9]{24,64}", "son unas 32 letras y números",
             "https://api.mistral.ai/v1/models"),
]
POR_CLAVE = {s.clave: s for s in SERVICIOS}


# ------------------------------------------------------------------------------ archivo de claves
def leer() -> dict:
    datos = {}
    try:
        for linea in SECRETS.read_text(encoding="utf-8-sig").splitlines():
            if "=" in linea and not linea.lstrip().startswith("#"):
                k, v = linea.split("=", 1)
                datos[k.strip()] = v.strip()
    except OSError:
        pass
    return datos


def clave(nombre: str, *alias: str) -> str | None:
    """v4.0: el valor de una clave para las herramientas de Nova: variable de entorno, secrets.env o el cofre del chat. Nunca lo imprime."""
    nombres = [v for n in (nombre, *alias) for v in dict.fromkeys((n, n.upper()))]
    for n in nombres:
        if os.environ.get(n):
            return os.environ[n]
    datos = {**cofre_voz(), **leer()}
    return next((datos[n] for n in nombres if datos.get(n)), None)


def cofre_voz() -> dict:
    """Las claves que el usuario guardo desde el chat (guardian_claves.py). En macOS y Linux no hay variable de usuario donde
    dejarlas: sin esto, las herramientas no las verian. Solo lectura."""
    voz = str(nova_comun.ANTIGRAVITY / "herramientas" / "voz")
    if voz not in sys.path:
        sys.path.append(voz)
    try:
        import guardian_claves
        return guardian_claves._valores()
    except (ImportError, OSError, ValueError):
        return {}


def falta(nombre: str) -> str:
    return f"Falta {nombre}: pidele a Nova 'quiero poner la clave de ...' (se abre la ventana de claves)"


def guardar(datos: dict) -> None:
    SECRETS.parent.mkdir(parents=True, exist_ok=True)
    lineas = ["# Claves de Nova (solo en este equipo; nunca se suben). Cambialas con: nova_claves.py"]
    lineas += [f"{k}={v}" for k, v in datos.items()]
    SECRETS.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    if os.name != "nt":
        os.chmod(SECRETS, 0o600)
    elif datos.get("GEMINI_API_KEY") and not nova_comun.casa_de_pruebas():  # v3.2: Nova Voz Live y el guardian la buscan en las variables de Windows
        import subprocess
        try:  # la clave va por una variable del proceso, nunca en la linea de comandos
            subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                            "[Environment]::SetEnvironmentVariable('GEMINI_API_KEY', $env:NOVA_CLAVE_TMP, 'User')"],
                           env={**os.environ, "NOVA_CLAVE_TMP": datos["GEMINI_API_KEY"]}, capture_output=True,
                           timeout=30, creationflags=0x08000000)
        except Exception:  # noqa: BLE001
            pass


def final(valor: str) -> str:
    """Los 4 ultimos caracteres, para reconocerla sin mostrarla."""
    return "..." + valor[-4:] if len(valor) >= 8 else "..."


# ------------------------------------------------------------------------------ comprobaciones
def limpiar(valor: str) -> str:
    """Quita espacios, saltos y comillas de copiar y pegar ("KEY=valor" tambien)."""
    v = (valor or "").strip().strip("'\"").strip()
    if "=" in v and re.fullmatch(r"[A-Z][A-Z0-9_]*=.+", v):
        v = v.split("=", 1)[1].strip().strip("'\"")
    return v


def revisar_formato(srv: Servicio, valor: str) -> tuple[bool, str]:
    """(valido, mensaje). Si no encaja pero parece de OTRO servicio, lo dice."""
    if not valor:
        return False, "Está vacía."
    if re.search(r"\s", valor):
        return False, "Tiene espacios o saltos de línea: copia solo la clave."
    if len(valor) > 300:
        return False, "Es demasiado larga para ser una clave: parece que has pegado otra cosa."
    if re.fullmatch(srv.formato, valor):
        return True, "Formato correcto."
    for otro in SERVICIOS:
        if otro is not srv and otro.formato != srv.formato and re.fullmatch(otro.formato, valor) \
                and not otro.formato.startswith("[A-Za-z0-9]"):  # los formatos genericos no sirven de pista
            return False, f"Esto parece una clave de {otro.nombre}, no de {srv.nombre}."
    return False, f"No parece una clave de {srv.nombre} ({srv.pista})."


def probar(srv: Servicio, valor: str, datos: dict | None = None) -> tuple[str, str]:
    """('ok' | 'mala' | 'sin_red' | 'sin_prueba', mensaje). La consulta no gasta y el valor nunca va en el log."""
    if not srv.prueba:
        return "sin_prueba", f"{srv.nombre} no tiene una consulta gratuita para comprobarla: solo se ha mirado el formato."
    url, cabeceras = srv.prueba, {"User-Agent": "Nova-Claves/1.0"}
    if srv.auth == "bearer":
        cabeceras["Authorization"] = f"Bearer {valor}"
    elif srv.auth == "google":
        cabeceras["x-goog-api-key"] = valor
    elif srv.auth == "raw":
        cabeceras["Authorization"] = valor
    elif srv.auth == "trello":
        clave_trello = (datos or {}).get("TRELLO_API_KEY", "")
        if not clave_trello:
            return "sin_prueba", "Para probar el token hace falta antes la clave de Trello."
        url += "&" + urllib.parse.urlencode({"key": clave_trello, "token": valor})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=cabeceras), timeout=TIMEOUT_S) as r:
            return ("ok", "Funciona: el servicio la ha aceptado.") if r.status < 300 else ("mala", f"Respuesta {r.status}.")
    except urllib.error.HTTPError as e:
        if e.code in (400, 401, 403):
            return "mala", f"{srv.nombre} la ha rechazado (error {e.code}): no vale o no tiene permiso."
        if e.code == 429:
            return "ok", "El servicio la reconoce (ahora mismo esta limitando consultas)."
        return "sin_red", f"{srv.nombre} no ha podido comprobarla ahora (error {e.code})."
    except (urllib.error.URLError, TimeoutError, OSError):
        return "sin_red", "No he podido conectar con el servicio (¿sin internet?)."


# ------------------------------------------------------------------------------ ventana
def ventana(solo: list[Servicio]) -> list[str]:
    import tkinter as tk
    import webbrowser
    from tkinter import messagebox, ttk

    if os.name == "nt":  # nitida en pantallas con escalado (125 %, 150 %...): sin esto Windows la estira y se ve borrosa
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001
            pass
    datos = leer()
    cambios: list[str] = []
    FONDO, TARJETA, TINTA, SUAVE, ACENTO, BIEN, MAL = ("#f4f2fb", "#ffffff", "#1f1b2e", "#6b6880", "#6d28d9",
                                                     "#15803d", "#b91c1c")
    raiz = tk.Tk()
    raiz.title("Nova · Tus claves")
    raiz.configure(bg=FONDO)
    raiz.minsize(660, 360)
    est = ttk.Style(raiz)
    est.theme_use("clam")
    est.configure("Fondo.TFrame", background=FONDO)
    est.configure("Tarjeta.TFrame", background=TARJETA)
    est.configure("Titulo.TLabel", background=FONDO, foreground=TINTA, font=("Segoe UI", 17, "bold"))
    est.configure("Sub.TLabel", background=FONDO, foreground=SUAVE, font=("Segoe UI", 10))
    est.configure("Nombre.TLabel", background=TARJETA, foreground=TINTA, font=("Segoe UI", 12, "bold"))
    est.configure("Para.TLabel", background=TARJETA, foreground=SUAVE, font=("Segoe UI", 9))
    est.configure("Estado.TLabel", background=TARJETA, font=("Segoe UI", 9))
    est.configure("Enlace.TLabel", background=TARJETA, foreground=ACENTO, font=("Segoe UI", 9, "underline"))
    est.configure("Accion.TButton", background=ACENTO, foreground="#ffffff", font=("Segoe UI", 9, "bold"),
                  borderwidth=0, padding=(12, 6))
    est.map("Accion.TButton", background=[("active", "#5b21b6")])
    est.configure("Mostrar.TCheckbutton", background=TARJETA, foreground=SUAVE, font=("Segoe UI", 8))

    cab = ttk.Frame(raiz, style="Fondo.TFrame", padding=(22, 18, 22, 6))
    cab.pack(fill="x")
    ttk.Label(cab, text="Tus claves de API", style="Titulo.TLabel").pack(anchor="w")
    ttk.Label(cab, text="Se guardan solo en este equipo. Nova no las ve, no las escribe y no las envía a nadie.\n"
                        "Cada clave se comprueba antes de guardarla.", style="Sub.TLabel",
              justify="left").pack(anchor="w", pady=(2, 0))

    # zona con scroll (con todas las claves no cabe en pantallas pequenas)
    marco = ttk.Frame(raiz, style="Fondo.TFrame")
    marco.pack(fill="both", expand=True, padx=12)
    lienzo = tk.Canvas(marco, bg=FONDO, highlightthickness=0)
    barra = ttk.Scrollbar(marco, orient="vertical", command=lienzo.yview)
    lista = ttk.Frame(lienzo, style="Fondo.TFrame")
    lista.bind("<Configure>", lambda _e: lienzo.configure(scrollregion=lienzo.bbox("all")))
    hueco = lienzo.create_window((0, 0), window=lista, anchor="nw")
    lienzo.bind("<Configure>", lambda e: lienzo.itemconfigure(hueco, width=e.width))
    lienzo.configure(yscrollcommand=barra.set)
    lienzo.pack(side="left", fill="both", expand=True)
    if len(solo) > 2:
        barra.pack(side="right", fill="y")
        raiz.bind_all("<MouseWheel>", lambda e: lienzo.yview_scroll(int(-e.delta / 120), "units"))

    def tarjeta(srv: Servicio) -> None:
        t = ttk.Frame(lista, style="Tarjeta.TFrame", padding=(16, 12))
        t.pack(fill="x", padx=10, pady=6)
        t.columnconfigure(0, weight=1)
        ttk.Label(t, text=srv.nombre, style="Nombre.TLabel").grid(row=0, column=0, sticky="w")
        enlace = ttk.Label(t, text="Conseguir la clave ↗", style="Enlace.TLabel", cursor="hand2")
        enlace.grid(row=0, column=1, columnspan=2, sticky="e")
        enlace.bind("<Button-1>", lambda _e: webbrowser.open(srv.url))
        ttk.Label(t, text=srv.para, style="Para.TLabel").grid(row=1, column=0, columnspan=3, sticky="w", pady=(0, 8))
        valor = tk.StringVar()
        campo = ttk.Entry(t, textvariable=valor, show="•", font=("Consolas", 10))
        campo.grid(row=2, column=0, sticky="ew", padx=(0, 8))
        ver = tk.BooleanVar(value=False)
        ttk.Checkbutton(t, text="ver", variable=ver, style="Mostrar.TCheckbutton",
                        command=lambda: campo.configure(show="" if ver.get() else "•")).grid(row=2, column=1, padx=(0, 8))
        actual = datos.get(srv.clave, "")
        estado = ttk.Label(t, style="Estado.TLabel", foreground=BIEN if actual else SUAVE,
                           text=f"Configurada (termina en {final(actual)})" if actual else "Sin configurar")
        estado.grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))

        def poner(texto: str, color: str) -> None:
            estado.configure(text=texto, foreground=color)
            raiz.update_idletasks()

        def comprobar_y_guardar() -> None:
            v = limpiar(valor.get())
            ok, msg = revisar_formato(srv, v)
            if not ok:
                poner(f"✗ {msg} No se ha guardado.", MAL)
                return
            poner("Comprobando con el servicio…", SUAVE)
            res, msg = probar(srv, v, datos)
            if res == "mala":
                poner(f"✗ {msg} No se ha guardado.", MAL)
                return
            pregunta = (f"{msg}\n\n¿Guardo la clave de {srv.nombre} que termina en {final(v)}?" if res == "ok" else
                        f"{msg}\n\nEl formato es correcto. ¿La guardo igualmente (termina en {final(v)})?")
            if not messagebox.askyesno("Guardar clave", pregunta, parent=raiz):
                poner("No se ha guardado (lo has cancelado).", SUAVE)
                return
            datos[srv.clave] = v
            guardar(datos)
            valor.set("")
            cambios.append(f"{srv.clave}: guardada ({'comprobada' if res == 'ok' else 'sin comprobar: ' + res})")
            poner(f"✓ Guardada (termina en {final(v)}){'' if res == 'ok' else ' · sin comprobar'}", BIEN)

        ttk.Button(t, text="Comprobar y guardar", style="Accion.TButton",
                   command=comprobar_y_guardar).grid(row=2, column=2)
        campo.bind("<Return>", lambda _e: comprobar_y_guardar())
        if len(solo) == 1:
            campo.focus_set()

    for s in solo:
        tarjeta(s)
    pie = ttk.Frame(raiz, style="Fondo.TFrame", padding=(22, 8, 22, 16))
    pie.pack(fill="x")
    ttk.Button(pie, text="Cerrar", style="Accion.TButton", command=raiz.destroy).pack(side="right")
    ttk.Label(pie, text="Archivo: ~/.gemini/config/secrets.env", style="Sub.TLabel").pack(side="left")
    alto = min(170 + 150 * len(solo), 760)
    raiz.geometry(f"700x{alto}")
    raiz.lift()
    raiz.attributes("-topmost", True)  # que salga delante de Antigravity
    raiz.after(600, lambda: raiz.attributes("-topmost", False))
    raiz.mainloop()
    return cambios


# ------------------------------------------------------------------------------ consola (sin pantalla)
def consola(solo: list[Servicio]) -> list[str]:
    if not sys.stdin or not sys.stdin.isatty():
        print("[CLAVES] Necesito una ventana o una terminal interactiva. Ejecutalo a mano: python nova_claves.py")
        return []
    datos = leer()
    cambios: list[str] = []
    print(f"\n[CLAVES] Se guardan solo en tu equipo: {SECRETS}. Enter = saltar.\n")
    for srv in solo:
        puesta = f" (configurada, termina en {final(datos[srv.clave])}; Enter = dejarla)" if datos.get(srv.clave) else ""
        print(f"- {srv.nombre}: {srv.para}\n  Consiguela en: {srv.url}")
        try:
            v = limpiar(getpass.getpass(f"  {srv.clave}{puesta}: "))
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not v:
            continue
        ok, msg = revisar_formato(srv, v)
        if not ok:
            print(f"  [X] {msg} No se guarda.")
            continue
        res, msg = probar(srv, v, datos)
        print(f"  {msg}")
        if res == "mala":
            print("  [X] No se guarda.")
            continue
        if input(f"  Guardo la que termina en {final(v)}? (s/n) [s]: ").strip().lower() == "n":
            continue
        datos[srv.clave] = v
        guardar(datos)
        cambios.append(f"{srv.clave}: guardada ({'comprobada' if res == 'ok' else 'sin comprobar: ' + res})")
    return cambios


def elegir(arg: str | None) -> list[Servicio]:
    if not arg:
        return SERVICIOS
    a = arg.upper().replace("-", "_")
    elegidos = [s for s in SERVICIOS if a in (s.clave, s.clave.replace("_API_KEY", ""), s.nombre.upper())
                or s.clave.startswith(a + "_")]
    return elegidos or SERVICIOS


def main() -> int:
    args = sys.argv[1:]
    servicio = args[args.index("--servicio") + 1] if "--servicio" in args and args.index("--servicio") + 1 < len(args) else None
    solo = elegir(servicio)
    if "--estado" in args:
        datos = leer()
        for s in SERVICIOS:
            print(f"  {'[x]' if datos.get(s.clave) else '[ ]'} {s.clave:20} {s.para}")
        return 0
    cambios: list[str] = []
    if "--consola" not in args:
        try:
            cambios = ventana(solo)
        except Exception as ex:  # sin pantalla o sin tkinter: la consola de siempre
            print(f"[CLAVES] Sin ventana ({type(ex).__name__}); sigo en la consola.")
            cambios = consola(solo)
    else:
        cambios = consola(solo)
    print(json.dumps({"cambios": cambios} if cambios else {"cambios": [], "nota": "sin cambios"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
