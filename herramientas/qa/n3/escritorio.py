# -*- coding: utf-8 -*-
"""QA n3 - escritorio Windows con pywinauto (ESC-04, ESC-06, ESC-07, ESC-09).

  python escritorio.py --proyecto P --salida DIR [--exe RUTA] [--tope S]

Corre con el Python de qa-n3 (lleva pywinauto y pillow; ver requirements.txt). pywinauto se importa al usarlo: si falta,
INCOMPLETO con el aviso de reinstalar el entorno. Config en <P>/qa.json:
  "escritorio": {"exe": "dist/app.exe", "args": [], "titulo": "regex de la ventana", "espera_s": 20,
                 "pantallas": [{"nombre": "inicio", "pasos": []},
                               {"nombre": "ajustes", "pasos": [{"clic": "Ajustes"}, {"espera_texto": "Preferencias"}]}],
                 "tamanos": [[1280, 800], [1920, 1080]]}
Pasos: {"clic": "titulo del control"}, {"rellenar": "campo", "valor": "x"} o {"rellenar": "campo", "valor_env": "VAR"}
(el valor de la variable nunca se guarda ni se imprime), {"espera_texto": "texto visible"}.
Las pantallas se recorren en orden y SIN reiniciar la app: cada una parte del estado en que dejo la anterior.

  ESC-04  abre el exe hasta la ventana principal (captura capturas/inicio.png)
  ESC-06  recorre las pantallas; FALLA si un paso no encuentra su control
  ESC-07  cierra la ventana y exige que el proceso termine en <= 10 s (si no, FALLA y lo mata)
  ESC-09  captura cada pantalla a cada tamano de "tamanos". Estado OK solo si se capturo: la valoracion visual es MANUAL.
El proceso se mata SIEMPRE al acabar. La logica de pywinauto va detras de `UiaReal` (adaptador) para poder simularla en tests.
Codigos: 0 OK, 1 FALLA, 2 INCOMPLETO, 3 config invalida.
"""
import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402

NOMBRE = "escritorio"
MSG_SIN_PYWINAUTO = "sin pywinauto: reinstala el entorno con qa/n3/instalar_entorno.py"
MSG_OTRO_SISTEMA = "las ventanas de escritorio solo se prueban solas en Windows (pywinauto): en macOS y Linux, a mano con la lista escritorio"
CIERRE_MAX_S = 10
PASOS_OK = ("clic", "rellenar", "espera_texto")
TODOS = ("ESC-04", "ESC-06", "ESC-07", "ESC-09")


class ControlNoEncontrado(Exception):
    """El adaptador no encontro el control o el texto pedido."""


class UiaReal:
    """Adaptador sobre pywinauto (backend uia). Interfaz que usa main():
    abrir(exe, args, titulo, espera_s), clic(t), rellenar(t, v), espera_texto(t, s), capturar(ruta),
    redimensionar(w, h), cerrar_y_esperar(max_s) -> bool (True si el proceso termino), matar()."""

    def __init__(self):
        from pywinauto import Application  # import perezoso: ImportError -> INCOMPLETO en main()
        self._Application = Application
        self.app = None
        self.win = None
        self.pid = None

    def abrir(self, exe, args, titulo, espera_s):
        cmd = subprocess.list2cmdline([str(exe)] + [str(a) for a in args])
        self.app = self._Application(backend="uia").start(cmd, timeout=espera_s)
        self.pid = self.app.process
        try:
            self.win = self.app.window(title_re=titulo) if titulo else self.app.top_window()
            self.win.wait("exists visible", timeout=espera_s)
        except Exception as e:
            raise ControlNoEncontrado(f"no aparecio la ventana en {espera_s} s: {type(e).__name__}") from e

    def _control(self, titulo, tipo=None, espera=5):
        kw = {"title": titulo}
        if tipo:
            kw["control_type"] = tipo
        ctrl = self.win.child_window(found_index=0, **kw)
        try:
            ctrl.wait("exists visible", timeout=espera)
        except Exception as e:
            raise ControlNoEncontrado(f"control «{titulo}» no encontrado") from e
        return ctrl

    def clic(self, titulo):
        ctrl = self._control(titulo)
        try:
            ctrl.click_input()
        except Exception as e:
            raise ControlNoEncontrado(f"control «{titulo}» no se pudo pulsar: {type(e).__name__}") from e

    def rellenar(self, titulo, valor):
        try:
            ctrl = self._control(titulo, "Edit", espera=3)
        except ControlNoEncontrado:
            ctrl = self._control(titulo)
        try:
            ctrl.set_edit_text(valor)
        except Exception:
            try:
                ctrl.click_input()
                ctrl.type_keys(re.sub(r"([{}+^%~()])", r"{\1}", valor), with_spaces=True, set_foreground=False)
            except Exception as e:
                raise ControlNoEncontrado(f"campo «{titulo}» no se pudo rellenar: {type(e).__name__}") from e

    def espera_texto(self, texto, segundos):
        ctrl = self.win.child_window(title_re=".*" + re.escape(texto) + ".*", found_index=0)
        try:
            ok = ctrl.exists(timeout=segundos)
        except Exception:
            ok = False
        if not ok:
            raise ControlNoEncontrado(f"texto «{texto}» no aparece")

    def capturar(self, ruta):
        self.win.capture_as_image().save(str(ruta))

    def redimensionar(self, w, h):
        import ctypes
        # SWP_NOMOVE | SWP_NOZORDER
        ctypes.windll.user32.SetWindowPos(int(self.win.handle), 0, 0, 0, int(w), int(h), 0x0002 | 0x0004)
        time.sleep(0.5)

    def cerrar_y_esperar(self, max_s):
        try:
            self.win.close()
        except Exception:
            pass
        fin = time.monotonic() + max_s
        while time.monotonic() < fin:
            try:
                if not self.app.is_process_running():
                    return True
            except Exception:
                return True
            time.sleep(0.25)
        return False

    def matar(self):
        if self.pid:
            comun.sistema.matar_arbol(self.pid)


def validar(cfg):
    """Devuelve un texto de error o None."""
    if not isinstance(cfg, dict):
        return 'el bloque "escritorio" del qa.json no es un objeto'
    if not isinstance(cfg.get("args", []), list):
        return "escritorio.args debe ser una lista"
    for k in ("espera_s",):
        if k in cfg and not isinstance(cfg[k], (int, float)):
            return f"escritorio.{k} debe ser un numero"
    if "titulo" in cfg:
        try:
            re.compile(cfg["titulo"])
        except (re.error, TypeError):
            return "escritorio.titulo no es una regex valida"
    for t in cfg.get("tamanos", []):
        if not (isinstance(t, list) and len(t) == 2 and all(isinstance(x, int) and x > 0 for x in t)):
            return "escritorio.tamanos: lista de [ancho, alto] enteros"
    for p in cfg.get("pantallas", []):
        if not isinstance(p, dict) or not p.get("nombre") or not isinstance(p.get("pasos", []), list):
            return "escritorio.pantallas: cada una necesita nombre y pasos (lista)"
        for s in p.get("pasos", []):
            if not isinstance(s, dict) or sum(k in s for k in PASOS_OK) != 1:
                return f"pantalla {p['nombre']}: cada paso lleva exactamente uno de {', '.join(PASOS_OK)}"
            if "rellenar" in s and sum(k in s for k in ("valor", "valor_env")) != 1:
                return f"pantalla {p['nombre']}: rellenar necesita valor o valor_env (uno)"
    return None


def slug(s):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", str(s)).strip("_") or "pantalla"


def captura_uniforme(ruta):
    """True si la imagen es de un solo color (ventana en blanco). None si no se puede comprobar (sin Pillow)."""
    try:
        from PIL import Image
        with Image.open(ruta) as im:
            ext = im.convert("RGB").getextrema()
        return all(lo == hi for lo, hi in ext)
    except Exception:
        return None


def main(argv=None, fabrica=None):
    ap = argparse.ArgumentParser(description="Escritorio Windows con pywinauto (ESC-04/06/07/09)")
    ap.add_argument("--proyecto", required=True)
    ap.add_argument("--salida", required=True)
    ap.add_argument("--exe")
    ap.add_argument("--tope", type=int, default=600, help="Segundos maximos en total (def. 600)")
    args = ap.parse_args(argv)
    fabrica = fabrica or UiaReal

    proyecto = Path(args.proyecto)
    if not proyecto.is_dir():
        comun.config_invalida(NOMBRE, f"no existe el proyecto {args.proyecto}")
    try:
        qa = comun.leer_qa_json(proyecto)
    except ValueError as e:
        comun.config_invalida(NOMBRE, str(e))
    if qa is None:
        comun.config_invalida(NOMBRE, f"no hay qa.json en {args.proyecto}")
    cfg = qa.get("escritorio") if isinstance(qa, dict) else None
    if cfg is None:
        comun.config_invalida(NOMBRE, 'el qa.json no tiene el bloque "escritorio"')
    err = validar(cfg)
    if err:
        comun.config_invalida(NOMBRE, err)
    if args.tope < 1:
        comun.config_invalida(NOMBRE, "--tope debe ser >= 1")

    salida = Path(args.salida)
    inf = comun.Informe(NOMBRE, salida, "Escritorio Windows (pywinauto, backend uia)")
    caps = salida / "capturas"
    caps.mkdir(parents=True, exist_ok=True)
    inf.datos.update({"capturas": [], "pantallas": [], "exe": None})
    inf.no_cubierto += [
        "ESC-09: las capturas las valora una persona (o Nova mirandolas); aqui OK solo significa que se capturaron",
        "ESC-05, ESC-08, ESC-10 a ESC-22 (consola visible, segunda copia, escalado, instalador, teclado, contraste...): manuales",
        "Solo se vigila el proceso principal de la app, no los procesos hijos que lance",
    ]
    inicio = time.monotonic()

    def fin(resumen):
        inf.datos["capturas"] = sorted(str(p.relative_to(salida)) for p in caps.glob("*.png"))
        inf.terminar(resumen)

    def incompleto(nc, aviso, ids=TODOS):
        for i in ids:
            if inf.ids.get(i) is None:
                inf.marcar(i, "INCOMPLETO")
        inf.incompleto = True
        inf.no_cubierto.insert(0, nc)
        inf.aviso(ids[0], aviso)

    exe_txt = args.exe or cfg.get("exe")
    if not exe_txt:
        incompleto("no cubierto: sin ejecutable (escritorio.exe o --exe)", "no hay ejecutable que abrir")
        fin("INCOMPLETO: sin ejecutable")
    exe = Path(exe_txt) if os.path.isabs(exe_txt) else (Path(exe_txt) if args.exe and Path(exe_txt).is_file() else proyecto / exe_txt)
    if not exe.is_file():
        incompleto("no cubierto: sin ejecutable (compila la app y repite)", f"el ejecutable no existe: {exe}")
        fin("INCOMPLETO: sin ejecutable")
    inf.datos["exe"] = str(exe)
    inf.notas.append(f"Ejecutable: {exe}")
    if fabrica is UiaReal and sys.platform != "win32":
        incompleto(MSG_OTRO_SISTEMA, "no hay automatizacion de ventanas en este sistema")
        fin("INCOMPLETO: solo Windows")
    try:
        ui = fabrica()
    except ImportError:
        incompleto(MSG_SIN_PYWINAUTO, "no se pudo importar pywinauto en este Python")
        fin("INCOMPLETO: sin pywinauto")

    espera_s = cfg.get("espera_s", 20)
    tamanos = [tuple(t) for t in cfg.get("tamanos", [])]
    pantallas = cfg.get("pantallas", [])
    pasado = lambda: time.monotonic() - inicio > args.tope  # noqa: E731
    cap_total = 0
    try:
        # ESC-04
        try:
            ui.abrir(str(exe), cfg.get("args", []), cfg.get("titulo"), espera_s)
            ui.capturar(caps / "inicio.png")
            u = captura_uniforme(caps / "inicio.png")
            if u:
                inf.aviso("ESC-04", "la captura inicial es de un solo color: la ventana puede estar en blanco")
            inf.marcar("ESC-04", "OK")
        except Exception as e:
            inf.fallo("ESC-04", f"no abrio hasta la ventana principal: {str(e).splitlines()[0][:200] if str(e) else type(e).__name__}")
            for i in ("ESC-06", "ESC-09"):
                inf.marcar(i, "INCOMPLETO")
            inf.no_cubierto.insert(0, "no cubierto: recorrido de pantallas (la app no abrio)")
            raise StopIteration
        # ESC-06 / ESC-09
        if not pantallas:
            inf.marcar("ESC-06", "INCOMPLETO")
            inf.incompleto = True
            inf.no_cubierto.insert(0, "no cubierto: recorrido de pantallas (sin escritorio.pantallas en el qa.json)")
        for p in pantallas:
            if pasado():
                inf.marcar("ESC-06", "INCOMPLETO")
                inf.incompleto = True
                inf.aviso("ESC-06", f"tope de tiempo: no se recorre la pantalla {p['nombre']}")
                inf.no_cubierto.insert(0, "no cubierto: pantallas sin recorrer (tope de tiempo)")
                break
            nom = slug(p["nombre"])
            res = "OK"
            for s in p.get("pasos", []):
                try:
                    if "clic" in s:
                        ui.clic(s["clic"])
                    elif "rellenar" in s:
                        if "valor_env" in s:
                            v = os.environ.get(s["valor_env"])
                            if not v:
                                inf.marcar("ESC-06", "INCOMPLETO")
                                inf.aviso("ESC-06", f"pantalla {p['nombre']}: falta la variable de entorno {s['valor_env']}")
                                res = "INCOMPLETO"
                                break
                        else:
                            v = str(s["valor"])
                        ui.rellenar(s["rellenar"], v)
                    else:
                        ui.espera_texto(s["espera_texto"], min(10, max(1, args.tope - (time.monotonic() - inicio))))
                except ControlNoEncontrado as e:
                    inf.fallo("ESC-06", f"pantalla {p['nombre']}: {e}")
                    res = "FALLA"
                    break
            try:
                ui.capturar(caps / (nom + ("_fallo" if res == "FALLA" else "") + ".png"))
                cap_total += 1
            except Exception as e:
                inf.aviso("ESC-09", f"pantalla {p['nombre']}: no se pudo capturar ({type(e).__name__})")
            if res == "OK":
                for w, h in tamanos:
                    try:
                        ui.redimensionar(w, h)
                        ui.capturar(caps / f"{nom}_{w}x{h}.png")
                        cap_total += 1
                    except Exception as e:
                        inf.aviso("ESC-09", f"pantalla {p['nombre']} a {w}x{h}: no se pudo capturar ({type(e).__name__})")
            inf.datos["pantallas"].append({"nombre": p["nombre"], "resultado": res})
            inf.notas.append(f"Pantalla {p['nombre']}: {res}")
        if pantallas and inf.ids.get("ESC-06") is None:
            inf.marcar("ESC-06", "OK")
        if not tamanos:
            inf.marcar("ESC-09", "INCOMPLETO")
            inf.no_cubierto.insert(0, "no cubierto: ESC-09 sin escritorio.tamanos en el qa.json")
        elif cap_total:
            inf.marcar("ESC-09", "OK")
            inf.notas.append("ESC-09: OK significa solo que se capturo; la valoracion visual es manual")
        else:
            inf.marcar("ESC-09", "INCOMPLETO")
        if any(i == "INCOMPLETO" for i in inf.ids.values()):
            inf.incompleto = True
    except StopIteration:
        pass
    finally:
        # ESC-07: cerrar y comprobar que el proceso termina; matar SIEMPRE
        try:
            if inf.ids.get("ESC-04") == "OK":
                if ui.cerrar_y_esperar(CIERRE_MAX_S):
                    inf.marcar("ESC-07", "OK")
                else:
                    inf.fallo("ESC-07", f"al cerrar la ventana el proceso siguio vivo mas de {CIERRE_MAX_S} s (se mato)")
            else:
                inf.marcar("ESC-07", "INCOMPLETO")
                inf.no_cubierto.insert(0, "no cubierto: ESC-07 (la app no llego a abrirse)")
        except Exception as e:
            inf.fallo("ESC-07", f"error al cerrar: {type(e).__name__}")
        finally:
            try:
                ui.matar()
            except Exception:
                pass
    fin(f"{len(pantallas)} pantallas, {cap_total} capturas, {len(inf.fallos)} fallos")


if __name__ == "__main__":
    main()
