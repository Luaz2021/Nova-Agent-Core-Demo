# -*- coding: utf-8 -*-
"""QA n3 - lanzador Android: instalar, abrir, flujos Maestro y logcat (MOV-05, MOV-06, MOV-07).

  python android.py --proyecto P --salida DIR [--apk RUTA] [--flujos DIR] [--dispositivo SERIAL] [--tope S]

Solo libreria estandar (vale el Python de Nova). Config en <P>/qa.json:
  "movil": {"apk": "build/apk/app-release.apk", "paquete": "com.x.y", "maestro": "qa_maestro", "ios": false,
            "espera_s": 5}

Que hace (en este orden; cada paso que no se puede dar deja el id en INCOMPLETO con su "no cubierto: ..."):
  1. Busca adb (PATH, luego ANDROID_HOME / ANDROID_SDK_ROOT \\platform-tools).
  2. `adb devices`: solo cuentan los de estado `device`; se eligen primero los FISICOS (serial que no empieza por emulator-).
     Un AVD ya abierto solo se usa con movil.permitir_avd=true (o --permitir-avd), desactivado por defecto. NUNCA arranca un emulador.
  3. APK: --apk > movil.apk > el .apk mas reciente de build/**.
  4. logcat -c, install -r (si falla: FALLA MOV-05), abre la app (monkey), espera, comprueba primer plano y captura
     capturas/inicio.png (MOV-05).
  5. Flujos Maestro (--flujos > movil.maestro) si hay `maestro` y YAML (MOV-07). Las variables ${X} de los YAML se pasan con
     `-e X=valor` solo si existen en el entorno; los valores NUNCA se guardan ni se imprimen (ni en maestro.log).
  6. logcat -d -> logcat.txt (lineas con Bearer / token= / password redactadas). FATAL EXCEPTION o "ANR in <paquete>" -> FALLA MOV-06.
Tope total (--tope, def. 900 s) y por comando; si se pasa -> INCOMPLETO.
Codigos: 0 OK, 1 FALLA, 2 INCOMPLETO, 3 config invalida.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402

NOMBRE = "android"
PAQUETE_OK = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)+$")
VAR_YAML = re.compile(r"\$\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}")
SENSIBLE = re.compile(r"(?i)bearer\s|token\s*[=:]|password|passwd")
PLANTILLA_IOS = "QA\\plantillas\\ios_maestro_github.yml"


class Tope(Exception):
    """Se agoto el tiempo total o el de un comando."""


class Ejecutor:
    """Lanza comandos con tope total y por comando. Mata el arbol de procesos al pasarse."""

    def __init__(self, tope_total, por_cmd=120):
        self.fin = time.monotonic() + tope_total
        self.por_cmd = por_cmd

    def restante(self):
        return self.fin - time.monotonic()

    def run(self, cmd, max_s=None, cwd=None):
        """-> (codigo, stdout_bytes, stderr_texto). Lanza Tope si se agota el tiempo."""
        lim = min(max_s or self.por_cmd, self.restante())
        if lim <= 0:
            raise Tope("tope total agotado")
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd)
        try:
            out, err = p.communicate(timeout=lim)
        except subprocess.TimeoutExpired:
            _matar(p)
            raise Tope(f"{Path(str(cmd[0])).stem} no termino en {int(lim)} s")
        return p.returncode, out, err.decode("utf-8", "replace")


def _matar(p):
    try:
        comun.sistema.matar_arbol(p.pid)
    except Exception:
        pass
    try:
        p.communicate(timeout=5)
    except Exception:
        pass


def texto(b):
    return b.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")


def buscar_adb():
    r = shutil.which("adb")
    if r:
        return r
    for v in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        base = os.environ.get(v)
        if base:
            for n in ("adb.exe", "adb"):
                c = Path(base) / "platform-tools" / n
                if c.is_file():
                    return str(c)
    return None


def dispositivos(salida_devices):
    """-> ([serial con estado device], [(serial, estado) del resto])."""
    listos, otros = [], []
    for ln in salida_devices.split("\n"):
        if "\t" not in ln:
            continue
        s, est = ln.split("\t", 1)
        est = est.strip().split()[0] if est.strip() else ""
        (listos if est == "device" else otros).append(s.strip() if est == "device" else (s.strip(), est))
    return listos, otros


def elegir_apk(proyecto, cli, cfg):
    """-> (ruta|None, motivo_si_no)."""
    if cli:
        p = Path(cli)
        return (p, None) if p.is_file() else (None, f"el APK indicado no existe: {cli}")
    if cfg:
        p = Path(cfg) if os.path.isabs(cfg) else proyecto / cfg
        return (p, None) if p.is_file() else (None, f"movil.apk no existe: {p} (flet build apk)")
    cands = [f for f in (proyecto / "build").rglob("*.apk")] if (proyecto / "build").is_dir() else []
    for base in (proyecto, *(d for d in proyecto.iterdir() if d.is_dir() and d.name != "node_modules")):  # 24/12: Expo, tambien en mobile/
        cands += (base / "android" / "app" / "build" / "outputs" / "apk").rglob("*.apk")
    if not cands:
        return None, "sin APK (flet build apk; en Expo: npx expo run:android --variant release)"
    return max(cands, key=lambda f: f.stat().st_mtime), None


def ocultar(s, valores):
    for v in valores:
        if v:
            s = s.replace(v, "[oculto]")
    return comun.limpiar(s)


def redactar_logcat(t):
    sal, n = [], 0
    for ln in t.split("\n"):
        if SENSIBLE.search(ln):
            sal.append("[linea redactada: posible token o clave]")
            n += 1
        else:
            sal.append(ln)
    return "\n".join(sal), n


def analizar_logcat(t, paquete):
    """-> (fallos[str], avisos[str])."""
    fallos, avisos = [], []
    lineas = t.split("\n")
    for i, ln in enumerate(lineas):
        if "FATAL EXCEPTION" in ln:
            ctx = " ".join(lineas[i:i + 4])
            m = re.search(r"Process:\s*([\w.]+)", ctx)
            if m and m.group(1) != paquete:
                avisos.append(f"FATAL EXCEPTION de otro proceso ({m.group(1)}), no de la app")
            else:
                fallos.append(f"FATAL EXCEPTION en logcat (linea {i + 1})")
        elif re.search(r"\bANR in " + re.escape(paquete) + r"\b", ln):
            fallos.append(f"ANR in {paquete} en logcat (linea {i + 1})")
    return fallos[:5], avisos[:5]


def leer_junit(ruta):
    """-> [(nombre, 'OK'|'FALLA'|'OMITIDO', mensaje)]; lanza ET.ParseError/OSError si no es legible."""
    res = []
    for tc in ET.parse(ruta).getroot().iter("testcase"):
        nombre = tc.get("name") or tc.get("classname") or "(sin nombre)"
        bad = tc.find("failure")
        if bad is None:
            bad = tc.find("error")
        if bad is not None:
            res.append((nombre, "FALLA", (bad.get("message") or bad.text or "").strip().splitlines()[0:1]))
        elif tc.find("skipped") is not None:
            res.append((nombre, "OMITIDO", []))
        else:
            res.append((nombre, "OK", []))
    return [(n, e, (m[0] if m else "")) for n, e, m in res]


def main():
    ap = argparse.ArgumentParser(description="Android: instalar, abrir, Maestro y logcat (MOV-05/06/07)")
    ap.add_argument("--proyecto", required=True)
    ap.add_argument("--salida", required=True)
    ap.add_argument("--apk")
    ap.add_argument("--flujos")
    ap.add_argument("--dispositivo")
    ap.add_argument("--permitir-avd", dest="permitir_avd", action="store_true",
                    help="Permite usar un AVD (emulator-*) YA arrancado si no hay movil fisico (nunca se arranca uno)")
    ap.add_argument("--tope", type=int, default=900, help="Segundos maximos en total (def. 900)")
    args = ap.parse_args()

    proyecto = Path(args.proyecto)
    if not proyecto.is_dir():
        comun.config_invalida(NOMBRE, f"no existe el proyecto {args.proyecto}")
    try:
        qa = comun.leer_qa_json(proyecto)
    except ValueError as e:
        comun.config_invalida(NOMBRE, str(e))
    if qa is None:
        comun.config_invalida(NOMBRE, f"no hay qa.json en {args.proyecto}")
    mov = qa.get("movil") if isinstance(qa, dict) else None
    if not isinstance(mov, dict):
        comun.config_invalida(NOMBRE, 'el qa.json no tiene el bloque "movil" ({"apk", "paquete", "maestro"})')
    paquete = mov.get("paquete")
    if not isinstance(paquete, str) or not PAQUETE_OK.match(paquete):
        comun.config_invalida(NOMBRE, 'movil.paquete falta o no es valido (esperado com.empresa.app)')
    try:
        espera = float(mov.get("espera_s", 5))
    except (TypeError, ValueError):
        comun.config_invalida(NOMBRE, "movil.espera_s no es un numero")
    permitir_avd = bool(args.permitir_avd or mov.get("permitir_avd"))
    if args.tope < 1:
        comun.config_invalida(NOMBRE, "--tope debe ser >= 1")

    salida = Path(args.salida)
    inf = comun.Informe(NOMBRE, salida, f"Android {paquete}")
    caps = salida / "capturas"
    caps.mkdir(parents=True, exist_ok=True)
    inf.datos.update({"paquete": paquete, "capturas": [], "flujos": [], "dispositivo": None, "apk": None})
    inf.no_cubierto += [
        "MOV-08 a MOV-12 y MOV-14 a MOV-16 (permisos, sin red, atras, rotacion, segundo plano, teclado, TalkBack): manuales",
        "MOV-13: solo hay capturas del dispositivo conectado (un tamano de pantalla); mirarlas y probar 360 px / tablet es manual",
        "Solo un dispositivo y una version de Android; no se prueba la tienda (MOV-23 a MOV-26)",
    ]
    if mov.get("ios"):
        inf.no_cubierto.append(f"iOS: solo por CI macOS con la plantilla `{PLANTILLA_IOS}`")
    ej = Ejecutor(args.tope)

    def incompleto(ids, nc, aviso, extra_nc=()):
        for i in ids:
            inf.marcar(i, "INCOMPLETO")
        inf.incompleto = True
        inf.no_cubierto[:0] = [nc, *extra_nc]
        if aviso:
            inf.aviso(ids[0], aviso)

    TODOS = ("MOV-05", "MOV-06", "MOV-07")

    def fin(resumen):
        inf.datos["capturas"] = sorted(str(p.relative_to(salida)) for p in caps.glob("*.png"))
        if inf.datos["capturas"]:
            inf.notas.append("Capturas: " + ", ".join(inf.datos["capturas"]))
        inf.terminar(resumen)

    # 1. adb
    adb = buscar_adb()
    if not adb:
        incompleto(TODOS, "no cubierto: sin adb", "adb no esta en el PATH ni en ANDROID_HOME/ANDROID_SDK_ROOT\\platform-tools",
                   ("Para cubrirlo: instalar las platform-tools de Android (winget install Google.PlatformTools)",))
        fin("INCOMPLETO: sin adb")

    try:
        # 2. dispositivos
        rc, out, err = ej.run([adb, "devices"], 30)
        listos, otros = dispositivos(texto(out))
        for s, est in otros:
            if est == "unauthorized":
                inf.aviso("MOV-05", f"{s}: unauthorized, acepta la depuración USB en el móvil")
            else:
                inf.aviso("MOV-05", f"{s}: estado {est}, no se usa")
        fisicos = [x for x in listos if not x.startswith("emulator-")]
        avds = [x for x in listos if x.startswith("emulator-")]
        if avds and not permitir_avd:
            inf.aviso("MOV-05", "hay un AVD abierto pero permitir_avd está desactivado (movil.permitir_avd o --permitir-avd); se ignora")
        candidatos = fisicos + (avds if permitir_avd else [])
        if not candidatos:
            incompleto(TODOS, "no cubierto: conecta el móvil por USB con depuración USB activada",
                       "adb no ve ningun movil fisico en estado device")
            inf.notas += [
                "Cómo activar la depuración USB: 1) Ajustes > Acerca del teléfono > tocar 7 veces \"Número de compilación\".",
                "2) Ajustes > Opciones de desarrollador > Depuración USB.",
                "3) Conectar el móvil por USB y aceptar la huella (RSA) del PC en el diálogo del móvil.",
                "4) Comprobar con `adb devices`: debe salir el serial con estado device.",
                "Alternativa opcional (desactivada por defecto): AVD ya arrancado con movil.permitir_avd=true; esta herramienta nunca arranca un emulador.",
            ]
            fin("INCOMPLETO: sin movil conectado")
        if args.dispositivo:
            if args.dispositivo not in candidatos:
                incompleto(TODOS, "no cubierto: conecta el móvil por USB con depuración USB activada",
                           f"el dispositivo pedido {args.dispositivo} no esta disponible (usables: {', '.join(candidatos)})")
                fin("INCOMPLETO: el dispositivo pedido no esta disponible")
            serie = args.dispositivo
        else:
            serie = candidatos[0]
            if len(candidatos) > 1:
                inf.aviso("MOV-05", f"hay {len(candidatos)} dispositivos usables; se usa {serie} (elige con --dispositivo)")
        A = [adb, "-s", serie]
        rc, out, _ = ej.run(A + ["shell", "getprop", "ro.product.model"], 30)
        modelo = texto(out).strip() or "(desconocido)"
        inf.datos["dispositivo"] = {"serie": serie, "modelo": modelo}
        inf.notas.append(f"Dispositivo: {serie} ({modelo})")

        # 3. APK
        apk, motivo = elegir_apk(proyecto, args.apk, mov.get("apk"))
        if apk is None:
            incompleto(TODOS, "no cubierto: sin APK", motivo, ("Para cubrirlo: flet build apk, flutter build apk o, en Expo, npx expo run:android --variant release; y repetir",))
            fin("INCOMPLETO: sin APK")
        inf.datos["apk"] = str(apk)
        inf.notas.append(f"APK: {apk}")

        # 4. instalar y abrir
        ej.run(A + ["logcat", "-c"], 30)
        rc, out, err = ej.run(A + ["install", "-r", str(apk)], 180)
        res_inst = texto(out) + "\n" + err
        instalado = rc == 0 and "Failure" not in res_inst
        if not instalado:
            ult = [x for x in res_inst.split("\n") if x.strip()][-1:] or ["(sin salida)"]
            inf.fallo("MOV-05", f"adb install -r fallo: {ult[0].strip()[:200]}")
            inf.marcar("MOV-07", "INCOMPLETO")
            inf.no_cubierto.insert(0, "no cubierto: flujos Maestro (la app no se instalo)")
        else:
            ej.run(A + ["shell", "monkey", "-p", paquete, "-c", "android.intent.category.LAUNCHER", "1"], 60)
            time.sleep(max(0.0, min(espera, ej.restante())))
            rc, out, _ = ej.run(A + ["shell", "dumpsys", "activity", "activities"], 60)
            lineas = [ln for ln in texto(out).split("\n") if "ResumedActivity" in ln or "mCurrentFocus" in ln]
            if lineas:
                en_primer_plano = any(paquete in ln for ln in lineas)
            else:
                rc, out2, _ = ej.run(A + ["shell", "pidof", paquete], 30)
                en_primer_plano = bool(texto(out2).strip())
                if en_primer_plano:
                    inf.aviso("MOV-05", "no se pudo leer la actividad en primer plano; la app tiene proceso (pidof)")
            rc, png, err = ej.run(A + ["exec-out", "screencap", "-p"], 60)
            hay_png = rc == 0 and png.startswith(b"\x89PNG")
            if hay_png:
                (caps / "inicio.png").write_bytes(png)
            if not en_primer_plano:
                inf.fallo("MOV-05", f"la app {paquete} no esta en primer plano tras abrirla (se cerro o no arranco)")
            elif not hay_png:
                inf.marcar("MOV-05", "INCOMPLETO")
                inf.aviso("MOV-05", "no se pudo capturar la pantalla (screencap)")
            else:
                inf.marcar("MOV-05", "OK")

            # 5. Maestro
            if inf.ids.get("MOV-05") == "FALLA":
                inf.marcar("MOV-07", "INCOMPLETO")
                inf.no_cubierto.insert(0, "no cubierto: flujos Maestro (la app no abre)")
            else:
                maestro_flujos(inf, ej, serie, proyecto, args.flujos or mov.get("maestro"), salida, caps)

        # 6. logcat
        try:
            rc, out, _ = ej.run(A + ["logcat", "-d"], 90)
            log, redactadas = redactar_logcat(texto(out))
            (salida / "logcat.txt").write_text(log, encoding="utf-8")
            if redactadas:
                inf.notas.append(f"logcat.txt: {redactadas} lineas redactadas por posible token o clave")
            fallos, avisos = analizar_logcat(log, paquete)
            for f in fallos:
                inf.fallo("MOV-06", f)
            for a in avisos:
                inf.aviso("MOV-06", a)
            inf.marcar("MOV-06", "OK")
        except Tope:
            raise
    except Tope as e:
        inf.incompleto = True
        for i in TODOS:
            if inf.ids.get(i) is None:
                inf.marcar(i, "INCOMPLETO")
        inf.aviso("MOV-05", f"se paso el tope de tiempo: {e}")
        inf.no_cubierto.insert(0, "no cubierto: parte del recorrido (tope de tiempo)")
    n_f = len(inf.fallos)
    fin(f"{paquete} en {inf.datos['dispositivo']['serie'] if inf.datos['dispositivo'] else '-'}: {n_f} fallos")


def maestro_flujos(inf, ej, serie, proyecto, flujos_cfg, salida, caps):
    """MOV-07. Marca el id y anota los flujos."""
    if not flujos_cfg:
        carpeta = None
    else:
        carpeta = Path(flujos_cfg) if os.path.isabs(flujos_cfg) else (
            Path(flujos_cfg) if Path(flujos_cfg).is_dir() and not (proyecto / flujos_cfg).is_dir() else proyecto / flujos_cfg)
    yamls = sorted(p for p in carpeta.glob("*.y*ml") if p.name.lower() != "config.yaml" and p.suffix in (".yaml", ".yml")) \
        if carpeta and carpeta.is_dir() else []
    maestro = shutil.which("maestro")
    if not yamls:
        inf.marcar("MOV-07", "INCOMPLETO")
        inf.incompleto = True
        inf.no_cubierto.insert(0, "no cubierto: sin flujos Maestro (gherkin_a_flujos.py --maestro)")
        return
    if not maestro:
        inf.marcar("MOV-07", "INCOMPLETO")
        inf.incompleto = True
        inf.no_cubierto.insert(0, "no cubierto: sin maestro (instalarlo en el PC)")
        inf.notas.append(f"Flujos Maestro encontrados ({len(yamls)}) pero sin ejecutar")
        return
    # variables
    usadas = {}
    for y in yamls:
        t = y.read_text(encoding="utf-8-sig", errors="replace")
        usadas[y] = sorted(set(VAR_YAML.findall(t)))
    todas = sorted({v for vs in usadas.values() for v in vs})
    presentes = [v for v in todas if os.environ.get(v)]
    valores = [os.environ[v] for v in presentes]
    ejecutables = [y for y in yamls if all(v in presentes for v in usadas[y])]
    sin_var = {y: [v for v in usadas[y] if v not in presentes] for y in yamls if y not in ejecutables}
    for y, vs in sin_var.items():
        inf.aviso("MOV-07", f"flujo {y.stem}: falta la variable de entorno {', '.join(vs)}; no se ejecuta (INCOMPLETO)")
        inf.notas.append(f"Flujo {y.stem}: INCOMPLETO (faltan variables: {', '.join(vs)})")
    inf.datos["flujos"] = [{"flujo": y.stem, "resultado": "INCOMPLETO", "faltan_variables": vs} for y, vs in sin_var.items()]
    inf.datos["variables_pasadas"] = presentes     # solo nombres
    if sin_var:
        inf.marcar("MOV-07", "INCOMPLETO")
        inf.incompleto = True
        inf.no_cubierto.insert(0, "no cubierto: flujos Maestro con variables de entorno sin definir")
    if not ejecutables:
        return
    xml = salida / "maestro.xml"
    objetivo = [str(carpeta)] if not sin_var else [str(y) for y in ejecutables]
    cmd = [maestro, "--device", serie, "test", *objetivo, "--format", "junit", "--output", str(xml)]
    for v in presentes:
        if any(v in usadas[y] for y in ejecutables):
            cmd += ["-e", f"{v}={os.environ[v]}"]
    inf.notas.append(f"maestro: {len(ejecutables)} flujos; variables pasadas (solo nombres): {', '.join(presentes) or 'ninguna'}")
    try:
        rc, out, err = ej.run(cmd, max(60, int(ej.restante())), cwd=str(caps))
    except Tope as e:
        inf.marcar("MOV-07", "INCOMPLETO")
        inf.incompleto = True
        inf.aviso("MOV-07", f"maestro: {e}")
        inf.no_cubierto.insert(0, "no cubierto: flujos Maestro (tope de tiempo)")
        raise
    log = ocultar(texto(out) + "\n" + err, valores)
    (salida / "maestro.log").write_text(log, encoding="utf-8")
    try:
        casos = leer_junit(xml)
    except (OSError, ET.ParseError):
        casos = None
    if casos is None:
        inf.marcar("MOV-07", "INCOMPLETO")
        inf.incompleto = True
        ult = [x for x in log.split("\n") if x.strip()][-1:] or ["(sin salida)"]
        inf.aviso("MOV-07", f"maestro (codigo {rc}) no dejo un junit legible: {ult[0][:200]}")
        inf.no_cubierto.insert(0, "no cubierto: flujos Maestro (maestro no produjo resultados)")
        return
    for nombre, est, msg in casos:
        inf.datos["flujos"].append({"flujo": nombre, "resultado": est})
        inf.notas.append(f"Flujo {nombre}: {est}")
        if est == "FALLA":
            inf.fallo("MOV-07", f"flujo Maestro {nombre}: {ocultar(msg, valores)[:200] or 'fallo sin mensaje'}")
    if not casos:
        inf.marcar("MOV-07", "INCOMPLETO")
        inf.aviso("MOV-07", "el junit de maestro no trae ningun caso")
    elif rc != 0 and not any(e == "FALLA" for _, e, _ in casos):
        inf.marcar("MOV-07", "INCOMPLETO")
        inf.aviso("MOV-07", f"maestro salio con codigo {rc} sin fallos en el junit")
    else:
        inf.marcar("MOV-07", "OK")


if __name__ == "__main__":
    main()
