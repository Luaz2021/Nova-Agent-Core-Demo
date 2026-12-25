"""14/12 (Claude, fase F1b): ESCALERA DE MODELOS POR REGLA.

Nova reparte el trabajo de codigo en peldaños: 0 flash (subagente Hydrogen high; OpenRouter via free_ai_router cuenta
aqui), 1 pro (subagente Hydrogen xhigh), 2 ventana (la propia Nova, Neon medium), 3 carbon (consulta de ventana).
Regla: 2 vueltas fallidas en la misma pieza -> subir un peldaño; al pasar la pieza, vuelve abajo.

Este modulo lee el transcript (SQLite `conversations/*.db` actual o JSONL antiguo, via nova_transcript), reconstruye "vueltas" (una comprobacion: QA nivel 1 o tests, con su salida) y
"piezas" (grupos de archivos que se van arreglando), avisa al subir de peldaño y apunta telemetria al cerrarse cada pieza.
Sin efectos al importar. Nunca lanza desde aviso(): los errores se tragan y el hook sigue.

  python nova_escalera.py resumen [--dias N] [--registro RUTA]   -> tabla por peldaño de las piezas registradas
                                  (los turnos de agy externo y los usos de free_ai_router se cuentan aparte / como peldaño 1)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

try:
    import nova_transcript
except ImportError:  # ejecutado desde otra carpeta
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import nova_transcript

ESCALERA = ["flash", "pro", "ventana", "carbon"]
_RANGO = {"flash": 0, "openrouter": 0, "pro": 1, "ventana": 2, "carbon": 3}
# copia local de nova_hook_turno.EXT_COMPILA (importarla crearia un ciclo)
EXT_COMPILA = {".java", ".kt", ".kts", ".py", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cs", ".php", ".dart", ".go", ".rs",
               ".c", ".cpp"}
RE_TESTS = re.compile(
    r"(?i)(\bpytest\b|-m\s+unittest|\btest_\w+\.py|\bnpm\s+(run\s+)?test\b|\bnpx\s+(jest|vitest)\b|gradlew\S*\s+.*test|"
    r"\bflutter\s+test\b|\bgo\s+test\b|\bcargo\s+test\b|\bmvn\b.*\btest\b|\bdotnet\s+test\b)")
RE_SALIDA = re.compile(r"exited with code (-?\d+)")
RE_PROYECTO = re.compile(r"--proyecto[\s=]+(?:\"([^\"]+)\"|'([^']+)'|(\S+))")
MAX_CERRADAS = 200


def _rango_max(peldanos) -> int:
    return max((_RANGO.get(p, 2) for p in peldanos), default=-1)


def _ruta_args(args) -> str:
    """Ruta de archivo de los args de una herramienta (misma logica que nova_verificacion._ruta_args)."""
    try:
        import nova_verificacion as nv

        return str(nv._ruta_args(args) or "")
    except Exception:
        if isinstance(args, dict):
            for k in ("Path", "TargetFile", "AbsolutePath", "FilePath", "path", "file_path"):
                if args.get(k):
                    return str(args[k])
        return ""


def _args_dict(args) -> dict:
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return {}
    return args if isinstance(args, dict) else {}


def _val(v) -> str:
    """Los transcripts reales traen cada argumento como TEXTO JSON ('"pro"', '"C:\\\\x"'): se decodifica si lo parece."""
    s = str(v if v is not None else "")
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        try:
            return str(json.loads(s))
        except ValueError:
            return s.strip('"')
    return s


def _comando(args) -> str:
    a = _args_dict(args)
    return _val(a.get("CommandLine") or a.get("command") or "")


def _peldano_de_modelo(modelo: str) -> str:
    """19/12 (escalera del usuario): Model EXPLICITO de un subagente ("Gemini Helium (Medium)", "gemini-4-neon-high"...).
    Hydrogen/Helium (y flash_lite) -> peldaño bajo: 'flash'; Helium/Hydrogen High o xhigh -> 'pro'; Neon -> 'ventana'
    (pesado); Carbon -> 'carbon'. Otro texto -> '' (no cuenta, como antes)."""
    m = re.sub(r"[^a-z0-9]+", " ", (modelo or "").lower()).strip()
    if not m:
        return ""
    if "carbon" in m:
        return "carbon"
    if "neon" in m:
        return "ventana"
    if re.search(r"\b(hydrogen|helium)\b", m):
        return "pro" if ("xhigh" in m or ("helium" in m and re.search(r"\bhigh\b", m))) else "flash"
    if m in ("flash lite", "flash_lite"):
        return "flash"
    return ""


def _peldano_de_llamada(nombre: str, args) -> str:
    a = _args_dict(args)
    if re.search(r"invoke_subagent|send_message", nombre):
        for k in ("TypeName", "Model", "AgentName", "Target", "Name", "AgentId"):  # Model: 'research' + Model 'flash'
            v = _val(a.get(k)).strip().lower()
            if v in ("pro", "flash"):
                return v
        return _peldano_de_modelo(_val(a.get("Model")))
    if nombre == "run_command":
        cmd = _comando(args)
        if "nova_consulta.py" in cmd:
            return "carbon"
        if "free_ai_router" in cmd:
            return "openrouter"
    return ""


def _clasificar(cmd: str) -> str:
    """'qa' | 'tests' | ''."""
    if "qa.py" in cmd and "nivel1" in cmd:
        return "qa"
    if RE_TESTS.search(cmd):
        return "tests"
    return ""


def _norm(p: str) -> str:
    return os.path.normcase(os.path.normpath(p))


def _raiz_qa(cmd: str) -> str:
    m = RE_PROYECTO.search(cmd)
    if not m:
        return ""
    return _norm(m.group(1) or m.group(2) or m.group(3) or "")


def analizar(transcript_path, conv: str = "") -> list[dict]:
    """Todas las piezas de la conversacion (abiertas y cerradas), en orden de aparicion. Nunca lanza."""
    try:
        return _analizar(str(transcript_path), conv or str(transcript_path))
    except Exception:
        return []


def _analizar(ruta: str, clave_conv: str) -> list[dict]:
    piezas: list[dict] = []
    cambiados: list[str] = []  # archivos cambiados desde la vuelta anterior
    usados: list[str] = []  # peldaños usados desde la vuelta anterior
    cola: list[tuple] = []  # run_command pendientes de salida: (cmd, clase, snapshot_cambiados, snapshot_usados, step)

    def peldano(us) -> str:
        if not us:
            return "ventana"
        return max(us, key=lambda p: _RANGO.get(p, 2))

    def nueva(step, archivos) -> dict:
        pid = hashlib.sha1(f"{clave_conv}:{step}".encode("utf-8", "replace")).hexdigest()[:10]
        p = {"id": pid, "archivos": set(archivos), "fallidas": 0, "vueltas": 0, "peldanos": [], "cerrada": False,
             "cierre": "", "peldano_final": "", "fallos_en": {}}
        piezas.append(p)
        return p

    def abiertas_con(arch) -> list[dict]:
        s = {_norm(a) for a in arch}
        return [p for p in piezas if not p["cerrada"] and s & {_norm(a) for a in p["archivos"]}]

    def vuelta(clase: str, resultado: str, cmd: str, cam: list[str], us: list[str], step) -> None:
        pel = peldano(us)
        if resultado == "fallo":
            if not cam:
                return  # repetir la prueba sin cambios no cuenta
            inter = abiertas_con(cam)
            p = inter[0] if inter else nueva(step, cam)
            p["archivos"].update(cam)
            p["fallidas"] += 1
            p["vueltas"] += 1
            p["peldanos"].append(pel)
            p["fallos_en"][pel] = p["fallos_en"].get(pel, 0) + 1
            return
        # resultado ok
        if cam:
            inter = abiertas_con(cam)
            p = inter[0] if inter else nueva(step, cam)
            p["archivos"].update(cam)
            p["vueltas"] += 1
            p["peldanos"].append(pel)
            p["cerrada"], p["cierre"], p["peldano_final"] = True, clase, pel
            return
        objetivo = piezas
        if clase == "qa":
            raiz = _raiz_qa(cmd)
            if raiz:
                objetivo = [p for p in piezas if all(_norm(a).startswith(raiz) for a in p["archivos"])]
        for p in objetivo:
            if p["cerrada"]:
                continue
            p["vueltas"] += 1
            p["cerrada"], p["cierre"] = True, clase
            p["peldano_final"] = p["peldanos"][-1] if p["peldanos"] else "ventana"

    if True:  # (sangria historica del bucle sobre el archivo)
        for o in nova_transcript.eventos(ruta):
            tipo = o.get("type")
            step = o.get("step_index", 0)
            if tipo == "PLANNER_RESPONSE":
                for tc in o.get("tool_calls") or []:
                    if not isinstance(tc, dict):
                        continue
                    nombre = str(tc.get("name") or "")
                    args = tc.get("args")
                    if re.search(r"write|edit|replace", nombre):
                        r = _ruta_args(args)
                        if r and os.path.isabs(r) and Path(r).suffix.lower() in EXT_COMPILA and r not in cambiados:
                            cambiados.append(r)
                    pel = _peldano_de_llamada(nombre, args)
                    if pel:
                        usados.append(pel)
                    if nombre == "run_command":
                        cmd = _comando(args)
                        clase = _clasificar(cmd)
                        if clase:
                            cola.append((cmd, clase, list(cambiados), list(usados), step))
                            cambiados.clear()
                            usados.clear()
                        else:
                            cola.append((cmd, "", None, None, step))
            elif tipo == "GENERIC":
                texto = str(o.get("content") or "")
                if not cola or not (RE_SALIDA.search(texto) or "QA NIVEL 1:" in texto):
                    continue
                cmd, clase, cam, us, st = cola.pop(0)
                if not clase:
                    continue
                resultado = ""
                if clase == "qa":
                    if "QA NIVEL 1: OK" in texto:
                        resultado = "ok"
                    elif "QA NIVEL 1: FALLA" in texto:
                        resultado = "fallo"
                else:
                    m = RE_SALIDA.search(texto)
                    if m:
                        resultado = "ok" if int(m.group(1)) == 0 else "fallo"
                if not resultado:  # INCOMPLETO / CORTADO / sin codigo: ni fallo ni cierre; lo hecho sigue acumulado
                    for a in cam or []:
                        if a not in cambiados:
                            cambiados.append(a)
                    usados[:0] = us or []
                    continue
                vuelta(clase, resultado, cmd, cam or [], us or [], st)
    return piezas


def _objetivo(p: dict) -> int | None:
    """Peldaño al que toca subir (0-3) o None si todavia no toca."""
    if p["cerrada"] or p["fallidas"] < 2:
        return None
    cand = min(3, p["fallidas"] // 2)
    usado = _rango_max(p["peldanos"])
    if usado >= cand:
        # los fallos del peldaño mas alto que se uso deben ser 2 para subir otro
        en_max = sum(n for k, n in p.get("fallos_en", {}).items() if _RANGO.get(k, 2) == usado)
        if en_max < 2:
            return None
        return min(3, usado + 1) if usado < 3 else None
    return cand


def _nombres(p: dict) -> str:
    n = sorted({Path(a).name for a in p["archivos"]})
    return ", ".join(n[:3]) + (" y mas" if len(n) > 3 else "")


def _texto_subida(p: dict, objetivo: int) -> str:
    cab = f"{_nombres(p)}: {p['fallidas']} vueltas fallidas"
    if objetivo == 0:
        return f"{cab}. Prueba con un subagente 'flash' (encargo concreto) antes de seguir a ciegas."
    if objetivo == 1:
        return (f"{cab}. Sube un peldaño: invoke_subagent con TypeName 'pro' y encargo concreto (archivos, error "
                "exacto, como comprobar). No sigas probando a ciegas.")
    if objetivo == 2:
        return f"{cab} (incluido 'pro'). Sube un peldaño: hazlo tu en tu ventana (Neon), sin delegar. No sigas probando a ciegas."
    return (f"{cab} (ya en tu ventana). Para y propon al usuario una consulta de ventana a Carbon: "
            "`<PYTHON> <NOVA_HOME>\\antigravity\\herramientas\\consultas\\nova_consulta.py nueva --titulo ... --pregunta ... "
            "--intentado ... --archivos ...`. No sigas probando a ciegas.")


def aviso(datos: dict, estado: dict, apuntar) -> str:
    """Texto del aviso de escalera ('' si no toca). Modifica `estado` (el llamador lo escribe). Nunca lanza."""
    try:
        return _aviso(datos, estado, apuntar)
    except Exception as ex:
        try:
            apuntar({"evento": "PreInvocation", "error_escalera": f"{type(ex).__name__}: {ex}"[:200]})
        except Exception:
            pass
        return ""


def _aviso(datos: dict, estado: dict, apuntar) -> str:
    transcript = str(datos.get("transcriptPath") or "")
    if not transcript or not Path(transcript).exists():
        return ""
    # sin mensajes del usuario = subagente: el aviso es solo para la Nova principal
    conv = str(datos.get("conversationId", ""))
    clave = "escalera:" + conv
    mem = estado.get(clave) if isinstance(estado.get(clave), dict) else {}
    fmt = nova_transcript.formato(transcript)
    if not mem.get("tp_visto"):  # una vez por conversacion: que formato llega de verdad (nunca el contenido)
        apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "transcript_info",
                 "tp_ext": Path(transcript).suffix.lower(), "tp_formato": fmt})
    try:
        hay_usuario = nova_transcript.hay_usuario(transcript)
        piezas = _analizar(transcript, conv or transcript) if hay_usuario else []
    except nova_transcript.TranscriptIlegible as ex:
        if mem.get("sin_parsear") != fmt:
            apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "escalera_sin_parsear",
                     "tp_ext": Path(transcript).suffix.lower(), "tp_formato": fmt, "motivo": str(ex)[:120]})
        estado.pop(clave, None)
        estado[clave] = {**mem, "tp_visto": True, "sin_parsear": fmt}
        return ""
    if not hay_usuario:
        estado.pop(clave, None)
        estado[clave] = {**mem, "tp_visto": True}
        return ""
    avisado = dict(mem.get("avisado") or {})
    cerradas = list(mem.get("cerradas") or [])
    lineas: list[str] = []
    for p in piezas:
        if p["cerrada"]:
            if p["id"] in avisado:
                lineas.append(f"ESCALERA: {_nombres(p)} paso ({p['cierre']}); lo siguiente vuelve a empezar abajo "
                              "(flash/OpenRouter si es pequeño).")
                avisado.pop(p["id"], None)
            if p["id"] not in cerradas:
                cerradas.append(p["id"])
                apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "escalera_pieza", "pieza": p["id"],
                         "peldano": p["peldano_final"], "peldanos": list(p["peldanos"]), "vueltas": p["vueltas"],
                         "fallidas": p["fallidas"], "a_la_primera": p["fallidas"] == 0, "cierre": p["cierre"], "externo": False,
                         "archivos": ", ".join(sorted(Path(a).name for a in p["archivos"]))[:150]})
            continue
        obj = _objetivo(p)
        if obj is None or obj <= avisado.get(p["id"], -1):
            continue
        avisado[p["id"]] = obj
        lineas.append(_texto_subida(p, obj))
        apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "escalera_aviso", "pieza": p["id"],
                 "objetivo": ESCALERA[obj], "fallidas": p["fallidas"]})
    estado.pop(clave, None)  # al final del dict: sobrevive al recorte list(estado.items())[-200:]
    estado[clave] = {"avisado": avisado, "cerradas": cerradas[-MAX_CERRADAS:], "bajar": [], "tp_visto": True}
    if not lineas:
        return ""
    return "ESCALERA (lo vigila un hook): " + " ".join(lineas[:3])


# ------------------------------------------------------------------------------------------------ CLI resumen
def _registro_por_defecto() -> Path:
    try:
        sys.path.insert(0, str(Path.home() / ".gemini" / "antigravity" / "scripts"))
        import nova_rutas

        d = nova_rutas.registros_dir(crear=True)
    except Exception:
        d = Path.home() / ".gemini" / "antigravity" / "memory" / "registros"
    return d / "telemetria_hooks.jsonl"


def resumen(registro: Path, dias: int | None = None) -> str:
    desde = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - dias * 86400)) if dias else ""
    filas: list[dict] = []
    externas: list[dict] = []  # piezas de agy externo (Claude): aparte, no se mezclan con las de Nova
    gratis: list[dict] = []  # usos de free_ai_router (OpenRouter/Groq): peldaño 1 de la escalera
    externos = sin_parsear = 0
    claves = ("escalera_pieza", "escalera_uso_gratis", "escalera_sin_parsear", '"externo"')
    try:
        with open(registro, encoding="utf-8", errors="replace") as f:
            for linea in f:
                if not any(c in linea for c in claves):
                    continue
                try:
                    o = json.loads(linea)
                except ValueError:
                    continue
                if desde and str(o.get("t", "")) < desde:
                    continue
                dec = o.get("decision")
                if dec == "escalera_pieza":
                    (externas if o.get("externo") else filas).append(o)
                elif dec == "escalera_uso_gratis":
                    (externas if o.get("externo") else gratis).append(o)
                elif dec == "escalera_sin_parsear":
                    sin_parsear += 1
                elif o.get("externo") is True and o.get("evento") == "PreInvocation":
                    externos += 1
    except OSError:
        pass
    pie = []
    if externos or externas:
        pie.append(f"agy externo (aparte, no cuenta arriba): {externos} turnos, {len(externas)} piezas/usos")
    if sin_parsear:
        pie.append(f"AVISO: {sin_parsear} transcripts que no se pudieron leer (evento escalera_sin_parsear)")
    if not filas and not gratis:
        return "\n".join(["sin piezas registradas", *pie])
    por: dict[str, list[dict]] = {}
    for o in filas:
        por.setdefault(str(o.get("peldano") or "?"), []).append(o)
    if gratis:
        por.setdefault("openrouter", [])

    def fila(nombre, lst) -> str:
        n = len(lst)
        media = sum(int(x.get("vueltas") or 0) for x in lst) / n if n else 0.0
        pct = 100 * sum(1 for x in lst if x.get("a_la_primera")) / n if n else 0.0
        usos = f"{len(gratis):>8}" if nombre in ("openrouter", "TOTAL") and gratis else f"{'':>8}"
        return f"{nombre:<12}{n:>7}{media:>10.1f}{pct:>11.0f}%{usos}"

    orden = [p for p in ["flash", "openrouter", "pro", "ventana", "carbon"] if p in por] + sorted(
        p for p in por if p not in ("flash", "openrouter", "pro", "ventana", "carbon"))
    sal = [f"{'peldano':<12}{'piezas':>7}{'vueltas':>10}{'a 1a':>12}{'usos':>8}"]
    sal += [fila(p, por[p]) for p in orden]
    sal.append(fila("TOTAL", filas))
    if gratis:
        prov: dict[str, int] = {}
        for o in gratis:
            k = f"{o.get('proveedor', '?')}:{o.get('modelo', '?')}"
            prov[k] = prov.get(k, 0) + 1
        sal.append("usos gratis (free_ai_router, peldano 1): " + ", ".join(f"{k} x{n}" for k, n in sorted(prov.items())))
    return "\n".join([*sal, *pie])


def _carpetas_conversaciones() -> list[Path]:
    base = Path.home() / ".gemini"
    return [base / "antigravity" / "conversations", base / "antigravity-cli" / "conversations"]


def _fuentes_conversaciones() -> list[Path]:
    """Un transcript por conversacion. Fuente buena = el JSONL de `brain/<conv>/.system_generated/logs` (lo que recibe el hook);
    el .db solo se usa para las conversaciones que no tienen JSONL en brain."""
    base = Path.home() / ".gemini"
    res: list[Path] = []
    vistas: set[str] = set()
    for raiz in (base / "antigravity" / "brain", base / "antigravity-cli" / "brain"):
        for d in sorted(raiz.glob("*")):
            logs = d / ".system_generated" / "logs"
            trozo = sorted((logs / "chunks" / "transcript").glob("*.jsonl")) if (logs / "chunks" / "transcript").is_dir() else []
            fuente = trozo[0] if trozo else (logs / "transcript.jsonl" if (logs / "transcript.jsonl").is_file() else None)
            if fuente:
                res.append(fuente)
                vistas.add(d.name)
    for carpeta in _carpetas_conversaciones():
        res += [p for p in sorted(carpeta.glob("*.db")) if p.stem not in vistas]
    return res


def _id_conv(ruta: Path) -> str:
    return ruta.stem if ruta.suffix == ".db" else next((p.name for p in ruta.parents if p.parent.name == "brain"), ruta.stem)


def reconstruir(registro: Path, dias: int | None = None, carpetas: list[Path] | None = None,
                fuentes: list[Path] | None = None) -> tuple[int, int, int]:
    """Recorre los transcripts (JSONL de brain; .db solo de respaldo) y apunta en `registro` las piezas cerradas que aun no
    estan (id de pieza). Rellena el historico que el hook no registro. Devuelve (conversaciones, piezas_nuevas, sin_leer)."""
    vistos: set[str] = set()
    try:
        with open(registro, encoding="utf-8", errors="replace") as f:
            for linea in f:
                if "escalera_pieza" in linea:
                    try:
                        vistos.add(str(json.loads(linea).get("pieza")))
                    except ValueError:
                        pass
    except OSError:
        pass
    limite = time.time() - dias * 86400 if dias else 0
    convs = nuevas = ilegibles = 0
    filas: list[dict] = []
    if fuentes is None:
        fuentes = [r for c in carpetas for r in sorted(c.glob("*.db")) + sorted(c.glob("*.jsonl"))] if carpetas is not None \
            else _fuentes_conversaciones()
    if True:
        for ruta in fuentes:
            try:
                if max(x.stat().st_mtime for x in (nova_transcript.trozos(ruta) or [ruta])) < limite:
                    continue
                if not nova_transcript.hay_usuario(ruta):
                    continue  # sin mensajes del usuario = subagente
                piezas = _analizar(str(ruta), _id_conv(ruta))
            except Exception:
                ilegibles += 1
                filas.append({"decision": "escalera_sin_parsear", "conv": _id_conv(ruta)[:8], "tp_ext": ruta.suffix.lower(),
                              "motivo": "reconstruir", "t": time.strftime("%Y-%m-%d %H:%M:%S")})
                continue
            convs += 1
            t = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(max(x.stat().st_mtime for x in (nova_transcript.trozos(ruta) or [ruta]))))
            for p in piezas:
                if not p["cerrada"] or p["id"] in vistos:
                    continue
                vistos.add(p["id"])
                nuevas += 1
                filas.append({"t": t, "evento": "PreInvocation", "conv": _id_conv(ruta)[:8], "decision": "escalera_pieza",
                              "pieza": p["id"], "peldano": p["peldano_final"], "peldanos": list(p["peldanos"]),
                              "vueltas": p["vueltas"], "fallidas": p["fallidas"], "a_la_primera": p["fallidas"] == 0,
                              "cierre": p["cierre"], "externo": False, "reconstruido": True,
                              "archivos": ", ".join(sorted(Path(a).name for a in p["archivos"]))[:150]})
    if filas:
        with open(registro, "a", encoding="utf-8") as f:
            for o in filas:
                f.write(json.dumps(o, ensure_ascii=False) + "\n")
    return convs, nuevas, ilegibles


def main(argv: list[str]) -> int:
    if argv and argv[0] == "reconstruir":
        dias, reg, i = None, None, 1
        while i < len(argv):
            if argv[i] == "--dias" and i + 1 < len(argv):
                dias, i = int(argv[i + 1]), i + 2
            elif argv[i] == "--registro" and i + 1 < len(argv):
                reg, i = Path(argv[i + 1]), i + 2
            else:
                i += 1
        c, n, e = reconstruir(reg or _registro_por_defecto(), dias)
        print(f"conversaciones leidas: {c}; piezas nuevas apuntadas: {n}; ilegibles: {e}")
        return 0
    if not argv or argv[0] != "resumen":
        print("uso: python nova_escalera.py resumen [--dias N] [--registro RUTA]\n"
              "     python nova_escalera.py reconstruir [--dias N] [--registro RUTA]   (rellena el historico desde las conversaciones)")
        return 2
    dias, reg = None, None
    i = 1
    while i < len(argv):
        if argv[i] == "--dias" and i + 1 < len(argv):
            dias = int(argv[i + 1])
            i += 2
        elif argv[i] == "--registro" and i + 1 < len(argv):
            reg = Path(argv[i + 1])
            i += 2
        else:
            i += 1
    print(resumen(reg or _registro_por_defecto(), dias))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
