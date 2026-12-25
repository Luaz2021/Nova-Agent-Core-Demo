r"""
TEST de niveles 0-10, regla cero, puerta real e INFORME.md de nova_seguridad.py (10/12/2026).
Standalone: imprime OK/MAL por comprobacion y sale con 1 si algo falla. Sin red: los escaneres externos (Semgrep, gitleaks,
OSV, nova_auditoria) se sustituyen por versiones falsas que no ejecutan nada. Todo en carpetas temporales.
Uso: <PYTHON> test_nova_seguridad_puerta.py
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import nova_seguridad as NS  # noqa: E402
import nova_seguridad_reglas as R  # noqa: E402

FALLOS = 0
TOTAL = 0


def comprueba(nombre: str, cond: bool, detalle: str = "") -> bool:
    global FALLOS, TOTAL
    TOTAL += 1
    if cond:
        print(f"OK  {nombre}")
    else:
        FALLOS += 1
        print(f"MAL {nombre}" + (f" -> {detalle}" if detalle else ""))
    return bool(cond)


ESTADO_OK = {"nova_auditoria": "OK", "npm-audit": "OK (sin dependencias JS)", "pip-audit": "OK (sin requirements.txt)",
             "reglas_propias": "OK", "semgrep": "OK", "osv-scanner": "OK", "gitleaks": "OK"}
REGLAS_ABIERTAS = ("rules_version = '2';\nservice cloud.firestore {\n  match /databases/{d}/documents {\n"
                   "    match /a/{x} { allow read, write: if true; }\n    match /b/{x} { allow read, write: if true; }\n"
                   "    match /c/{x} { allow read, write: if true; }\n  }\n}\n")
STORAGE_ABIERTO = ("rules_version = '2';\nservice firebase.storage {\n  match /b/{bucket}/o {\n    match /{all=**} {\n"
                   "      allow read: if true;\n      allow write: if request.resource.size < 5 * 1024 * 1024;\n    }\n  }\n}\n")


def proyecto(base: Path, nombre: str = "demo", git: bool = True, archivos: dict | None = None) -> Path:
    p = base / nombre
    p.mkdir(parents=True, exist_ok=True)
    if git:
        (p / ".git").mkdir(exist_ok=True)
    for rel, txt in (archivos if archivos is not None else {"app.js": "console.log('hola');\n"}).items():
        f = p / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(txt, encoding="utf-8")
    return p


def falsear_escaneres(estado: dict | None = None) -> None:
    """Sustituye los escaneres externos: sin red, sin ejecutar nada."""
    est = dict(estado or ESTADO_OK)
    NS._auditoria_base = lambda carpeta: ([], [], {k: est[k] for k in ("nova_auditoria", "npm-audit", "pip-audit")})
    NS._semgrep = lambda carpeta: ([], est["semgrep"], [])
    NS._osv = lambda carpeta: ([], est["osv-scanner"], [])
    NS._gitleaks = lambda carpeta, tmp: ([], est["gitleaks"], [])


def correr_main(argv: list[str], salida: Path) -> tuple[int, str]:
    NS.SALIDA_BASE = salida
    viejo, buf = sys.argv, io.StringIO()
    sys.argv = ["nova_seguridad.py"] + argv
    try:
        with contextlib.redirect_stdout(buf):
            rc = NS.main()
    finally:
        sys.argv = viejo
    return rc, buf.getvalue()


def carpeta_de_salida(salida: Path) -> Path:
    return next(d for d in salida.iterdir() if d.is_dir())


def correr_puerta(destino: Path) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = NS.puerta(destino)
    return rc, buf.getvalue()


def montar_salida(base: Path, nombre: str, cands: list[dict], estados: dict | None = None, resolver: dict | None = None,
                  findings=None, nivel: int = 2) -> Path:
    """Carpeta de salida sintetica: candidatos.json, estado.json y una VERIFICACION.md con todo resuelto salvo `resolver`.
    resolver = {id: marca o None (None = quitar la fila)}; el resto de CRITICA/ALTA -> [DESCARTADO: motivo]."""
    d = base / nombre
    d.mkdir(parents=True)
    for i, c in enumerate(cands, 1):
        c.setdefault("id", f"C{i:03d}")
        c.setdefault("herramienta", "reglas_propias")
        c.setdefault("donde", "app.js:1")
        c.setdefault("que", "fallo de prueba")
    txt = NS.plantilla_verificacion(Path("demo"), nivel, cands, None)
    for c in cands:
        marca = (resolver or {}).get(c["id"], "[DESCARTADO: falso positivo de la prueba, app.js:1]")
        if marca is None:
            txt = re.sub(rf"(?m)^\| {c['id']} \|.*\n", "", txt)
        else:
            txt = re.sub(rf"(?m)^(\| {c['id']} \|[^\n]*\|) \[PENDIENTE\] \|\s*$", rf"\1 {marca} |", txt)
    txt = txt.replace(NS.MARCA, "[NO APLICA: prueba]")
    (d / "VERIFICACION.md").write_text(txt, encoding="utf-8")
    (d / "candidatos.json").write_text(json.dumps(cands), encoding="utf-8")
    (d / "estado.json").write_text(json.dumps({"escaneres": estados or ESTADO_OK}), encoding="utf-8")
    if findings is not None:
        (d / "findings.json").write_text(findings if isinstance(findings, str) else json.dumps(findings), encoding="utf-8")
    return d


FINDINGS_VALIDO = [{"verdict": "rejected", "fingerprint": "demo-1", "title": "Ejemplo descartado",
                    "description": "Candidato descartado en la prueba.", "claimed_root_cause": "Ninguna",
                    "trace": [{"kind": "entrypoint", "file": "app.js", "line": 1, "scope": "main", "description": "Entrada de ejemplo"}],
                    "evidence": [{"file": "app.js", "line": 1, "description": "Linea de ejemplo"}],
                    "reason": "No hay camino real desde la entrada hasta el sumidero."}]
CRITICA = {"sev": "CRITICA", "que": "Regla de Firebase abierta (prueba)", "donde": "firestore.rules:5"}
ALTA = {"sev": "ALTA", "que": "CORS abierto (prueba)", "donde": "server.js:3"}


# ----------------------------------------------------------------------------------------------------------------------
def prueba_niveles(base: Path) -> None:
    print("== niveles")
    comprueba("NIVELES tiene exactamente 0..10", sorted(NS.NIVELES) == list(range(11)), str(sorted(NS.NIVELES)))
    campos_ok = all(all(getattr(n, c) for c in ("titulo", "puntos", "nota", "herramientas", "donde")) for n in NS.NIVELES.values())
    comprueba("todos los niveles traen titulo, puntos, nota, herramientas y donde", campos_ok)
    comprueba("9 y 10 son donde=staging", NS.NIVELES[9].donde == "staging" and NS.NIVELES[10].donde == "staging")
    comprueba("del 1 al 8 nunca staging", all(NS.NIVELES[n].donde != "staging" for n in range(1, 9)))
    comprueba("los puntos de 6-10 piden evidencia",
              all("evidencia" in p for n in range(6, 11) for p in NS.NIVELES[n].puntos),
              str([p[:40] for n in range(6, 11) for p in NS.NIVELES[n].puntos if "evidencia" not in p]))
    comprueba("herramientas del 6: Semgrep, Bandit, Threat Dragon", all(x in NS.NIVELES[6].herramientas for x in ("Semgrep", "Bandit", "Threat Dragon")))
    comprueba("herramientas del 7: Schemathesis, Hypothesis, ffuf", all(x in NS.NIVELES[7].herramientas for x in ("Schemathesis", "Hypothesis", "ffuf")))
    comprueba("herramientas del 8: Trivy, Checkov", all(x in NS.NIVELES[8].herramientas for x in ("Trivy", "Checkov")))
    comprueba("herramientas del 9 y 10", "Caido" in NS.NIVELES[9].herramientas and "k6" in NS.NIVELES[10].herramientas)
    comprueba("normas 9-10 en la nota (sin DoS contra Google/Firebase, terceros simulados, alertas de gasto)",
              all(("Google/Firebase" in NS.NIVELES[n].nota and "simulados" in NS.NIVELES[n].nota and "alertas de gasto" in NS.NIVELES[n].nota)
                  for n in (9, 10)))
    comprueba("AGENTS.md acepta nivel 10", NS.RE_NIVEL_AGENTS.search("**Seguridad:** nivel 10").group(1) == "10")
    p = proyecto(base, "p_niveles", archivos={"app.js": "x\n", "firestore.rules": REGLAS_ABIERTAS, "storage.rules": STORAGE_ABIERTO})
    (p / "AGENTS.md").write_text("**Seguridad:** nivel 9\n", encoding="utf-8")
    comprueba("nivel_del_proyecto lee el 9", NS.nivel_del_proyecto(p) == 9)

    arch = R.leer_proyecto(p)
    cands = R.analizar_todo(arch)
    for i, c in enumerate(cands, 1):
        c["id"] = f"C{i:03d}"
    txt = NS.plantilla_verificacion(p, 10, cands, arch)
    comprueba("VERIFICACION nivel 10 trae las secciones 0..10", all(f"## Nivel {n} ·" in txt for n in range(11)))
    comprueba("VERIFICACION nivel 10 incluye los puntos de 6-10",
              all(f"- {pt}: [PENDIENTE]" in txt for n in range(6, 11) for pt in NS.NIVELES[n].puntos))
    comprueba("la cabecera pide la evidencia como peticion -> respuesta o archivo:linea",
              "EVIDENCIA" in txt and "peticion -> respuesta" in txt and "archivo:linea" in txt)
    comprueba("niveles 9-10 dicen SOLO STAGING", txt.count("COPIA de STAGING con permiso escrito") >= 2)
    comprueba("nivel 3 pide reglas de Firestore Y de Storage con rules-unit-testing",
              "Reglas de Firestore probadas con @firebase/rules-unit-testing" in txt and "Reglas de Storage probadas con @firebase/rules-unit-testing" in txt)
    comprueba("nivel 3 trae la tabla de candidatos de reglas", "### Candidatos de reglas de Firestore y Storage" in txt)
    fila_fs = [ln for ln in txt.splitlines() if ln.startswith("| `firestore.rules:")]
    fila_st = [ln for ln in txt.splitlines() if ln.startswith("| `storage.rules:")]
    comprueba("la tabla incluye las reglas de Firestore (3 abiertas)", len(fila_fs) == 3, str(fila_fs))
    comprueba("la tabla incluye storage.rules (lectura publica y escritura sin usuario)", len(fila_st) == 2 and any("Storage" in x and "ALTA" in x for x in fila_st), str(fila_st))
    comprueba("las filas de la tabla de reglas NO las lee la puerta como filas de candidatos",
              not any(NS.RE_FILA.match(x) for x in fila_fs + fila_st))
    comprueba("nivel 4: RLS de Supabase/Postgres, reglas Firebase encadenadas, claves de servicio en cliente y cadenas",
              all(x in txt for x in ("RLS de Supabase/Postgres", "Reglas de Firebase encadenadas", "Claves de servicio en el cliente", "IDOR + XSS")))
    comprueba("nivel 4 sin IA: la inyeccion de prompt lleva la opcion [NO APLICA: motivo]", "Inyeccion de prompt: si no hay IA" in txt and "[NO APLICA: motivo]" in txt)
    p_ia = proyecto(base, "p_ia", archivos={"bot.py": "import openai\nclient = openai.OpenAI()\n"})
    txt_ia = NS.plantilla_verificacion(p_ia, 4, [], R.leer_proyecto(p_ia))
    comprueba("nivel 4 con IA detectada: el punto cita el archivo", "hay IA en el codigo: bot.py:1 (openai)" in txt_ia, txt_ia[txt_ia.find("Inyeccion"):][:160])
    comprueba("un nivel 4 llega hasta el 4 y no trae el 5", "## Nivel 4 ·" in txt_ia and "## Nivel 5 ·" not in txt_ia)
    # storage.rules: lo que el analizador de reglas dice
    st = [c for c in cands if c["donde"].startswith("storage.rules")]
    comprueba("storage.rules se analiza: escritura solo con tamano -> ALTA; lectura if true -> CRITICA",
              {c["sev"] for c in st} == {"ALTA", "CRITICA"}, str([(c["sev"], c["que"]) for c in st]))
    modo_prueba = R.analizar_firebase_rules([("firestore.rules", ".rules", "service cloud.firestore {\n match /x/{y} {\n"
                                             "  allow read, write: if request.time < timestamp.date(2026, 12, 31);\n }\n}\n")])
    comprueba("regla en modo prueba (request.time < fecha) = CRITICA", [c["sev"] for c in modo_prueba] == ["CRITICA"], str(modo_prueba))
    segura = R.analizar_firebase_rules([("storage.rules", ".rules", "service firebase.storage {\n match /b/{b}/o {\n match /u/{uid}/{f} {\n"
                                        "  allow write: if request.auth != null && request.auth.uid == uid;\n  allow read: if isOwner(uid);\n }}}\n")])
    comprueba("regla de Storage correcta (uid) o con funcion propia: sin candidatos", segura == [], str(segura))


def prueba_puerta(base: Path) -> None:
    print("== puerta")
    d = montar_salida(base, "p_abierta", [dict(CRITICA), dict(ALTA)])
    rc, out = correr_puerta(d)
    comprueba("puerta 0 con todo marcado", rc == 0, f"rc={rc} {out[-300:]}")
    d = montar_salida(base, "p_pend", [dict(CRITICA)])
    v = d / "VERIFICACION.md"
    v.write_text(v.read_text(encoding="utf-8") + "\n- punto olvidado: [PENDIENTE]\n", encoding="utf-8")
    rc, out = correr_puerta(d)
    comprueba("puerta 1 con un [PENDIENTE]", rc == 1 and "PENDIENTE" in out, f"rc={rc} {out[-200:]}")
    d = montar_salida(base, "p_crit", [dict(CRITICA), dict(ALTA)], resolver={"C001": "[CONFIRMADO]"})
    rc, out = correr_puerta(d)
    comprueba("puerta 1 con CRITICA sin resolver (CONFIRMADO sin arreglar)", rc == 1 and "CONFIRMADO sin arreglar" in out, f"rc={rc} {out[-200:]}")
    d = montar_salida(base, "p_fila", [dict(CRITICA), dict(ALTA)], resolver={"C001": None})
    rc, out = correr_puerta(d)
    comprueba("puerta 1 con una CRITICA que no esta en la tabla de VERIFICACION", rc == 1 and "no aparece en la tabla" in out, f"rc={rc} {out[-200:]}")
    d = montar_salida(base, "p_arr", [dict(CRITICA)], resolver={"C001": "[ARREGLADO: firestore.rules:5 ahora exige request.auth.uid]"})
    rc, out = correr_puerta(d)
    comprueba("puerta 0 con CRITICA [ARREGLADO: ...]", rc == 0, f"rc={rc} {out[-200:]}")
    est = dict(ESTADO_OK, semgrep="ERROR: Semgrep codigo 2: sin red")
    d = montar_salida(base, "p_err", [dict(CRITICA)], estados=est)
    rc, out = correr_puerta(d)
    comprueba("puerta 3 con un escaner en ERROR en estado.json", rc == 3 and "ERROR" in out, f"rc={rc} {out[-200:]}")
    est = {k: v for k, v in ESTADO_OK.items() if k != "gitleaks"}
    d = montar_salida(base, "p_noejec", [dict(CRITICA)], estados=est)
    rc, out = correr_puerta(d)
    comprueba("puerta 3 si un escaner no se ejecuto (sin clave en estado.json)", rc == 3 and "gitleaks" in out, f"rc={rc} {out[-200:]}")
    d = montar_salida(base, "p_raro", [dict(CRITICA)], estados=dict(ESTADO_OK, osv_x="LIMPIO???"))
    rc, out = correr_puerta(d)
    comprueba("puerta 3 con un estado desconocido (no se toma por limpio)", rc == 3, f"rc={rc} {out[-200:]}")
    d = montar_salida(base, "p_noinst", [dict(CRITICA)], estados=dict(ESTADO_OK, gitleaks="NO INSTALADO"))
    rc, out = correr_puerta(d)
    comprueba("NO INSTALADO avisa pero no se cuenta como limpio ni bloquea (politica de siempre)", rc == 0 and "AVISO gitleaks" in out, f"rc={rc} {out[-200:]}")

    print("== puerta: findings.json")
    d = montar_salida(base, "f_valido", [dict(CRITICA)], findings=FINDINGS_VALIDO)
    rc, out = correr_puerta(d)
    comprueba("findings.json valido: no cierra la puerta", rc == 0 and "findings.json valido" in out, f"rc={rc} {out[-300:]}")
    d = montar_salida(base, "f_invalido", [dict(CRITICA)], findings=[{"verdict": "confirmed"}])
    rc, out = correr_puerta(d)
    comprueba("findings.json invalido: puerta 1", rc == 1 and "findings.json no pasa" in out, f"rc={rc} {out[-300:]}")
    d = montar_salida(base, "f_roto", [dict(CRITICA)], findings="{no es json")
    rc, out = correr_puerta(d)
    comprueba("findings.json ilegible: puerta 1", rc == 1, f"rc={rc} {out[-300:]}")
    d = montar_salida(base, "f_sin_node", [dict(CRITICA)], findings=FINDINGS_VALIDO)
    viejo = NS._node
    NS._node = lambda: None
    try:
        rc, out = correr_puerta(d)
    finally:
        NS._node = viejo
    comprueba("node ausente con findings.json: puerta 3 (error de herramienta)", rc == 3 and "node no esta instalado" in out, f"rc={rc} {out[-300:]}")
    d = montar_salida(base, "f_sin_node_pero_sin_findings", [dict(CRITICA)])
    NS._node = lambda: None
    try:
        rc, out = correr_puerta(d)
    finally:
        NS._node = viejo
    comprueba("node ausente SIN findings.json: la puerta sigue como siempre (0)", rc == 0, f"rc={rc} {out[-300:]}")


def prueba_regla_cero(base: Path) -> None:
    print("== regla cero")
    falsear_escaneres()
    viejo_alc = NS.ALCANCE_PY
    NS.ALCANCE_PY = base / "no_existe" / "nova_alcance.py"  # en proceso: que el respaldo local sea lo que se prueba
    try:
        p = proyecto(base, "sin_git", git=False)
        rc, out = correr_main([str(p), "--nivel", "2"], base / "s1")
        comprueba("carpeta sin .git: exit 4 y mensaje REGLA CERO", rc == 4 and "REGLA CERO" in out, f"rc={rc} {out[-300:]}")
        comprueba("con regla cero no se crea carpeta de salida ni se escanea", not (base / "s1").exists() or not list((base / "s1").iterdir()))
        p = proyecto(base, "git_sin_codigo", archivos={"LEEME.md": "solo docs\n", "foto.png": "x"})
        rc, out = correr_main([str(p), "--nivel", "2"], base / "s2")
        comprueba("con .git pero sin ningun archivo de codigo: exit 4", rc == 4 and "REGLA CERO" in out, f"rc={rc} {out[-300:]}")
        p = proyecto(base, "con_todo")
        rc, out = correr_main([str(p), "--nivel", "2"], base / "s3")
        comprueba("con .git y codigo: pasa la regla cero (el exit ya no es 4)", rc in (0, 1) and "regla cero superada" in out, f"rc={rc} {out[-300:]}")
        comprueba("el respaldo se nota en el mensaje (nova_alcance no disponible)", "respaldo local" in out)
        sub = p / "src" / "web"
        sub.mkdir(parents=True)
        (sub / "x.js").write_text("1\n", encoding="utf-8")
        comprueba("respaldo: una subcarpeta de un repo con .git vale (sube hasta la raiz)", NS.tiene_codigo_fuente_respaldo(sub)[0])
        p9 = proyecto(base, "p9")
        rc, out = correr_main([str(p9), "--nivel", "9"], base / "s4")
        comprueba("nivel 9 sin nova_alcance: exit 4 (falla cerrado)", rc == 4 and "staging" in out.lower(), f"rc={rc} {out[-300:]}")
        rc, out = correr_main([str(p9), "--nivel", "10"], base / "s4b")
        comprueba("nivel 10 sin nova_alcance: exit 4", rc == 4, f"rc={rc} {out[-300:]}")

        # modulo falso inyectado: no depende de nova_core real
        falso = base / "alcance_falso.py"
        falso.write_text(
            "from pathlib import Path\n"
            "def tiene_codigo_fuente(c):\n    return True, 'falso: hay codigo'\n"
            "def requisitos_staging(raiz):\n"
            "    f = Path(raiz) / 'ALCANCE.md'\n"
            "    return (True, []) if f.is_file() else (False, ['falta ALCANCE.md firmado', 'falta la alerta de gasto'])\n",
            encoding="utf-8")
        NS.ALCANCE_PY = falso
        rc, out = correr_main([str(p9), "--nivel", "9"], base / "s5")
        comprueba("nivel 9 sin ALCANCE (modulo falso): exit 4 y dice lo que falta",
                  rc == 4 and "falta ALCANCE.md firmado" in out and "falta la alerta de gasto" in out, f"rc={rc} {out[-300:]}")
        comprueba("nivel 9 sin requisitos: no escribio ninguna salida", not (base / "s5").exists() or not list((base / "s5").iterdir()))
        (p9 / "ALCANCE.md").write_text("permiso escrito\n", encoding="utf-8")
        rc, out = correr_main([str(p9), "--nivel", "9"], base / "s6")
        comprueba("nivel 9 con ALCANCE (modulo falso): pasa la regla cero", rc in (0, 1) and "regla cero superada" in out, f"rc={rc} {out[-300:]}")
        v = carpeta_de_salida(base / "s6") / "VERIFICACION.md"
        comprueba("nivel 9: la VERIFICACION trae los niveles 0..9", "## Nivel 9 ·" in v.read_text(encoding="utf-8") and "## Nivel 10 ·" not in v.read_text(encoding="utf-8"))
        p2 = proyecto(base, "p2_sin_alcance")
        rc, out = correr_main([str(p2), "--nivel", "2"], base / "s7")
        comprueba("nivel 2 con modulo falso: no pide ALCANCE (solo staging lo pide)", rc in (0, 1) and "falso: hay codigo" in out, f"rc={rc} {out[-300:]}")
        # modulo roto
        roto = base / "alcance_roto.py"
        roto.write_text("def (:\n", encoding="utf-8")
        NS.ALCANCE_PY = roto
        rc, out = correr_main([str(p9), "--nivel", "10"], base / "s8")
        comprueba("nivel 10 con nova_alcance que no se importa: exit 4", rc == 4, f"rc={rc} {out[-300:]}")
        rc, out = correr_main([str(p2), "--nivel", "2"], base / "s9")
        comprueba("nivel 2 con nova_alcance roto: usa el respaldo y sigue", rc in (0, 1) and "respaldo local" in out, f"rc={rc} {out[-300:]}")
    finally:
        NS.ALCANCE_PY = viejo_alc

    # modulo REAL, si ya existe
    if not NS.ALCANCE_PY.is_file():
        print("SALTADO: no existe nova_core/nova_alcance.py (lo crea el otro programador); sin caso con el modulo real")
        return
    p = proyecto(base, "real_ok")
    ok, msgs = NS.regla_cero(p, 2)
    comprueba("la ruta es fija y no depende de entorno", NS.ALCANCE_PY == Path.home() / ".gemini" / "nova_core" / "nova_alcance.py")
    comprueba("modulo REAL: tiene_codigo_fuente acepta un proyecto con .git y codigo", ok and "respaldo" not in " ".join(msgs), str(msgs))
    ok, msgs = NS.regla_cero(proyecto(base, "real_sin_git", git=False), 2)
    comprueba("modulo REAL: sin .git no pasa", not ok, str(msgs))
    ok, msgs = NS.regla_cero(p, 9)
    comprueba("modulo REAL: nivel 9 sin permiso/ALCANCE no pasa y dice lo que falta", not ok and len(msgs) >= 1, str(msgs))


def rellenar_fichas(txt: str) -> str:
    for campo, valor in (("Escenario", "un atacante anonimo desde internet lee los datos del proyecto"), ("Confianza", "media"),
                         ("Refutacion", "leido el codigo y no se ha podido desmontar, app.js:1")):
        txt = re.sub(rf"(?m)^(- {campo} [^:\n]*:) \[PENDIENTE\]$", rf"\1 {valor}", txt)
    return txt


def prueba_informe_y_max(base: Path) -> None:
    print("== INFORME.md y --max")
    falsear_escaneres()
    viejo_alc = NS.ALCANCE_PY
    NS.ALCANCE_PY = base / "no_existe" / "nova_alcance.py"
    try:
        p = proyecto(base, "con_reglas", archivos={"app.js": "x\n", "firestore.rules": REGLAS_ABIERTAS, "storage.rules": STORAGE_ABIERTO,
                                                   "server.js": "app.get('/u/:id', (req, res) => res.json({}));\n"})
        salida = base / "sal_informe"
        rc, out = correr_main([str(p), "--nivel", "3", "--max", "1"], salida)
        d = carpeta_de_salida(salida)
        comprueba("el escaneo con candidatos graves da rc 1", rc == 1, f"rc={rc} {out[-300:]}")
        inf = (d / "INFORME.md").read_text(encoding="utf-8") if (d / "INFORME.md").is_file() else ""
        comprueba("INFORME.md existe", bool(inf))
        comprueba("cabecera: proyecto, fecha, nivel y commit", all(x in inf for x in ("**Proyecto:** con_reglas", "**Fecha:**", "**Nivel de auditoria:** 3", "**Commit revisado:**")))
        comprueba("una seccion por nivel 0..3", all(f"## Nivel {n} ·" in inf for n in range(4)) and "## Nivel 4 ·" not in inf)
        cands = json.loads((d / "candidatos.json").read_text(encoding="utf-8"))
        graves = [c for c in cands if c["sev"] in ("CRITICA", "ALTA", "MEDIA")]
        comprueba("hay candidatos para las fichas", len(graves) >= 5, str(len(graves)))
        fichas_ok = all(f"### {c['id']} ·" in inf and f"`evidencias/antes/{c['id']}.*` [PENDIENTE]" in inf
                        and f"`evidencias/despues/{c['id']}.*` [PENDIENTE]" in inf for c in graves)
        comprueba("cada CRITICA/ALTA/MEDIA tiene su ficha con Antes y Despues [PENDIENTE]", fichas_ok)
        comprueba("la ficha lleva Fallo, Gravedad, Dónde, Arreglo, Antes y Después",
                  all(x in inf for x in ("- **Fallo:**", "- **Gravedad:**", "- **Dónde:**", "- **Arreglo:**", "- **Antes:**", "- **Después:**")))
        fin = inf.split("## Qué cambiar antes de publicar", 1)[-1]
        comprueba("'Qué cambiar antes de publicar' lista todas las fichas", all(f"- [ ] {c['id']} " in fin for c in graves))
        comprueba("existen evidencias/antes y evidencias/despues", (d / "evidencias" / "antes").is_dir() and (d / "evidencias" / "despues").is_dir())
        (d / "INFORME.md").write_text("a mano\n", encoding="utf-8")
        # misma carpeta (mismo minuto): el informe y la VERIFICACION se respetan
        rc2, _ = correr_main([str(p), "--nivel", "3", "--max", "1"], salida)
        comprueba("segundo escaneo en la misma carpeta no pisa INFORME.md", (d / "INFORME.md").read_text(encoding="utf-8") == "a mano\n")
        con_informe = correr_puerta(d)[0]
        os.remove(d / "INFORME.md")
        comprueba("la puerta no mira INFORME.md (con o sin el, el mismo resultado)", correr_puerta(d)[0] == con_informe)

        # --max 1: ninguna CRITICA/ALTA queda fuera
        altas = [c for c in cands if c["sev"] in ("CRITICA", "ALTA")]
        paquete = (d / "PAQUETE.md").read_text(encoding="utf-8")
        ver = (d / "VERIFICACION.md").read_text(encoding="utf-8")
        comprueba("hay mas CRITICA/ALTA que el --max (1)", len(altas) > 1, str(len(altas)))
        comprueba("--max 1: TODAS las CRITICA/ALTA estan en el PAQUETE", all(f"### {c['id']} ·" in paquete for c in altas))
        comprueba("--max 1: TODAS las CRITICA/ALTA estan en la tabla de VERIFICACION", all(re.search(rf"(?m)^\| {c['id']} \|", ver) for c in altas))
        ver_fichas = rellenar_fichas(ver)
        resuelta = re.sub(r"(?m)^(\| C\d{3,} \|[^\n]*\|) \[PENDIENTE\] \|\s*$", r"\1 [DESCARTADO: sin camino desde la entrada, app.js:1] |", ver_fichas).replace(NS.MARCA, "[NO APLICA: prueba]")
        (d / "VERIFICACION.md").write_text(resuelta, encoding="utf-8")
        rc, out = correr_puerta(d)
        comprueba("puerta 0 tras resolver todas (las de fuera del --max incluidas)", rc == 0, f"rc={rc} {out[-300:]}")
        ultima = altas[-1]["id"]
        (d / "VERIFICACION.md").write_text(re.sub(rf"(?m)^\| {ultima} \|[^\n]*\n", "", resuelta), encoding="utf-8")
        rc, out = correr_puerta(d)
        comprueba("una CRITICA/ALTA fuera del --max y sin fila en VERIFICACION cierra la puerta (1)", rc == 1 and ultima in out, f"rc={rc} {out[-300:]}")
    finally:
        NS.ALCANCE_PY = viejo_alc


def prueba_verificador(base: Path) -> None:
    print("== verificador: descartes, fichas y CWE")
    for i, (marca, vale) in enumerate((
            ("[DESCARTADO: falso positivo]", False), ("[DESCARTADO]", False), ("[DESCARTADO: ]", False),
            ("[DESCARTADO: app.js:1]", False), ("[DESCARTADO: no es explotable, lo he mirado]", False),
            ("[DESCARTADO: el id sale de la sesion, app/u/[id]/route.ts:3]", True),
            ("[DESCARTADO: exige token, curl sin sesion -> 401]", True),
            ("[DESCARTADO: la regla no se despliega, salida: 0 coincidencias]", True))):
        d = montar_salida(base, f"v_desc{i}", [dict(CRITICA)], resolver={"C001": marca})
        rc, out = correr_puerta(d)
        comprueba(f"descarte {marca} -> puerta {0 if vale else 1}", rc == (0 if vale else 1), f"rc={rc} {out[-300:]}")
    media = {"sev": "MEDIA", "que": "PII en logs (prueba)"}
    d = montar_salida(base, "v_media", [dict(media)], resolver={"C001": "[DESCARTADO: falso positivo]"})
    comprueba("un MEDIA descartado sin prueba tambien bloquea", correr_puerta(d)[0] == 1)
    d = montar_salida(base, "v_punto", [dict(CRITICA)])
    v = d / "VERIFICACION.md"
    v.write_text(v.read_text(encoding="utf-8") + "\n- XSS: [DESCARTADO: no pasa nada]\n", encoding="utf-8")
    comprueba("un descarte sin prueba fuera de la tabla tambien bloquea", correr_puerta(d)[0] == 1)

    nueva = [dict(CRITICA, ficha=1, cwe="CWE-862")]
    d = montar_salida(base, "v_ficha", nueva)
    v = d / "VERIFICACION.md"
    plantilla = NS.plantilla_verificacion(Path("demo"), 2, nueva)
    comprueba("la plantilla trae la ficha con escenario, confianza, refutacion y CWE",
              all(x in plantilla for x in ("### Ficha C001 · CRITICA", "CWE-862", "- Escenario (", "- Confianza (", "- Refutacion (")))
    rc, out = correr_puerta(d)
    comprueba("ficha rellenada con NO APLICA: puerta 1", rc == 1 and "ficha incompleta" in out, f"rc={rc} {out[-300:]}")
    base_txt = v.read_text(encoding="utf-8")

    def con(escenario: str, confianza: str, refutacion: str) -> tuple[int, str]:
        txt = base_txt
        for campo, valor in (("Escenario", escenario), ("Confianza", confianza), ("Refutacion", refutacion)):
            txt = re.sub(rf"(?m)^(- {campo} [^:\n]*:).*$", lambda m: f"{m.group(1)} {valor}", txt)
        v.write_text(txt, encoding="utf-8")
        return correr_puerta(d)

    bien = ("un anonimo con el SDK web lee y borra todos los documentos", "alta", "probado en el emulador, firestore.rules:5")
    rc, out = con(*bien)
    comprueba("ficha completa: puerta 0", rc == 0, f"rc={rc} {out[-300:]}")
    rc, out = con(bien[0], "media", "lanzado en el emulador sin usuario:\n```\nsalida: 200 con datos\n```")
    comprueba("refutacion en varias lineas con salida: puerta 0", rc == 0, f"rc={rc} {out[-300:]}")
    for nombre, args in (("sin escenario", ("", bien[1], bien[2])), ("confianza inventada", (bien[0], "total", bien[2])),
                         ("confianza sin elegir", (bien[0], "alta/media/baja", bien[2])),
                         ("refutacion sin prueba", (bien[0], bien[1], "lo he mirado y es real"))):
        rc, out = con(*args)
        comprueba(f"ficha {nombre}: puerta 1", rc == 1 and "ficha incompleta" in out, f"rc={rc} {out[-300:]}")
    v.write_text(base_txt.split("## Fichas de verificacion")[0], encoding="utf-8")
    rc, out = correr_puerta(d)
    comprueba("borrar las fichas de un escaneo nuevo: puerta 1", rc == 1 and "sin ficha" in out, f"rc={rc} {out[-300:]}")

    # informe antiguo: candidatos sin "ficha" y VERIFICACION sin la seccion de fichas
    d = montar_salida(base, "v_antiguo", [dict(CRITICA)])
    v = d / "VERIFICACION.md"
    v.write_text(v.read_text(encoding="utf-8").split("## Fichas de verificacion")[0], encoding="utf-8")
    comprueba("informe antiguo (sin fichas) con descarte probado se sigue leyendo: puerta 0", correr_puerta(d)[0] == 0)

    falsear_escaneres()
    viejo_alc = NS.ALCANCE_PY
    NS.ALCANCE_PY = base / "no_existe" / "nova_alcance.py"
    try:
        p = proyecto(base, "v_cwe", archivos={"app.js": "x\n", "firestore.rules": REGLAS_ABIERTAS})
        correr_main([str(p), "--nivel", "2"], base / "v_sal")
        d = carpeta_de_salida(base / "v_sal")
        cands = json.loads((d / "candidatos.json").read_text(encoding="utf-8"))
        comprueba("escaneo nuevo: CRITICA con ficha y CWE en candidatos.json",
                  bool(cands) and all(c["ficha"] == 1 and c["cwe"] == "CWE-862" for c in cands), str(cands)[:200])
        comprueba("el CWE sale en PAQUETE, INFORME y VERIFICACION",
                  all("CWE-862" in (d / f).read_text(encoding="utf-8") for f in ("PAQUETE.md", "INFORME.md", "VERIFICACION.md")))
    finally:
        NS.ALCANCE_PY = viejo_alc


def prueba_rutas_y_fuera(base: Path) -> None:
    print("== permisos por ruta y mirada desde fuera (--url)")
    import http.server
    import threading

    class App(http.server.BaseHTTPRequestHandler):
        server_version, sys_version = "trampa", ""

        def do_GET(self):
            ok = self.path in ("/", "/pedidos/1", "/.git/HEAD")
            self.send_response(200 if ok else 404)
            self.send_header("Content-Type", "application/octet-stream" if "git" in self.path else "application/json")
            self.end_headers()

        do_HEAD = do_GET

        def log_message(self, *a):
            pass

    codigo = ("from flask import Flask\napp = Flask(__name__)\n@app.get('/pedidos/<int:id>')\ndef ver(id):\n    return Pedido.query.get(id)\n"
              "@app.delete('/pedidos/<int:id>')\ndef borrar(id):\n    Pedido.query.filter_by(id=id).delete()\n")
    falsear_escaneres()
    p = proyecto(base, "conrutas", archivos={"app.py": codigo})
    s = base / "sal_rutas3"
    rc, _ = correr_main([str(p), "--nivel", "3"], s)
    d = carpeta_de_salida(s)
    est = json.loads((d / "estado.json").read_text(encoding="utf-8"))["escaneres"]
    ver = (d / "VERIFICACION.md").read_text(encoding="utf-8")
    cands = json.loads((d / "candidatos.json").read_text(encoding="utf-8"))
    comprueba("RUTAS.md, rutas.json y la matriz del nivel 3 dicen quien entra", (d / "RUTAS.md").is_file() and (d / "rutas.json").is_file()
              and "| GET | `/pedidos/<int:id>` | app.py:3 | Cualquiera |" in ver)
    comprueba("las ALTA de permisos llevan su ficha y su CWE", sum(c["sev"] == "ALTA" and c.get("ficha") == 1 for c in cands) == 2 and ver.count("### Ficha ") == 2
              and all(c["cwe"] for c in cands), str(cands))
    comprueba("nivel 3 sin --url: SIN REVISAR, nunca OK", est.get("mirar_fuera", "").startswith("SIN REVISAR"), str(est))
    s = base / "sal_rutas2"
    correr_main([str(p), "--nivel", "2"], s)
    est2 = json.loads((carpeta_de_salida(s) / "estado.json").read_text(encoding="utf-8"))["escaneres"]
    comprueba("nivel 2: no se pide arrancar la app (proporcional)", "mirar_fuera" not in est2 and "mirar_fuera" not in NS.ESCANERES_ESPERADOS)
    s = base / "sal_web"
    correr_main([str(proyecto(base, "webestatica")), "--nivel", "3"], s)
    est3 = json.loads((carpeta_de_salida(s) / "estado.json").read_text(encoding="utf-8"))["escaneres"]
    comprueba("proyecto sin rutas: no ensucia el estado", not {"mirar_fuera", "permisos_rutas"} & set(est3), str(est3))
    s = base / "sal_mala"
    rc, out = correr_main([str(p), "--url", "https://example.com"], s)
    comprueba("--url a un sitio de fuera: rc 2 y no se escanea nada", rc == 2 and "RECHAZADA" in out and not s.exists(), out)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), App)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    pausa, NS.MF.PAUSA = NS.MF.PAUSA, 0.01
    try:
        s = base / "sal_url"
        correr_main([str(p), "--nivel", "3", "--url", f"http://127.0.0.1:{srv.server_port}"], s)
    finally:
        srv.shutdown()
        srv.server_close()
        NS.MF.PAUSA = pausa
    d = carpeta_de_salida(s)
    cands = json.loads((d / "candidatos.json").read_text(encoding="utf-8"))
    inf, paq = (d / "INFORME.md").read_text(encoding="utf-8"), (d / "PAQUETE.md").read_text(encoding="utf-8")
    comprueba("con --url: FUERA.md y el .git expuesto entra como CRITICA con ficha", (d / "FUERA.md").is_file() and any(c["herramienta"] == "mirar_fuera" and c["sev"] == "CRITICA"
              and c.get("ficha") for c in cands), str(cands))
    comprueba("con --url: la ruta abierta queda confirmada en el PAQUETE", "Confirmado con la app en marcha: `GET /pedidos/1 sin sesion -> 200`" in paq)
    comprueba("el informe unico lleva las dos partes nuevas", "## Quién puede entrar en cada ruta" in inf and "## Lo que se ve desde fuera" in inf)
    s = base / "sal_apagada"
    rc, _ = correr_main([str(p), "--url", f"http://127.0.0.1:{srv.server_port}"], s)
    comprueba("con --url y la app apagada: ERROR y rc 3, no limpio", rc == 3)


def prueba_salta_director(base: Path, reales: dict) -> None:
    """23/12: lo de .director (paquetes y diffs del director) no se cuenta como codigo; lo mismo fuera, si."""
    falso = "sk_" + "live_" + "4eC39HqLyjWDarjtT1zdp7dc"
    codigo = f'STRIPE_KEY = "{falso}"\nimport hashlib\nh = hashlib.md5(password.encode())\n'
    p = proyecto(base, "con_director", archivos={"pago.py": codigo, ".director/paquete.py": codigo,
                                                 ".director/sub/pago.py": codigo})
    for nombre, fn in reales.items():
        setattr(NS, nombre, fn)
    donde = lambda cs: [c["donde"].replace("\\", "/") for c in cs]
    aud, _, est = NS._auditoria_base(p)
    comprueba(".director: nova_auditoria ve el secreto de fuera", any(x.startswith("pago.py") for x in donde(aud)), str((est, aud)))
    comprueba(".director: nova_auditoria no mira dentro", not any(".director" in x for x in donde(aud)), str(donde(aud)))
    leidos = [x[0] for x in R.leer_proyecto(p)]
    comprueba(".director: reglas propias leen solo lo de fuera", leidos == ["pago.py"], str(leidos))
    tmp = base / "tmp_gitleaks"
    tmp.mkdir(exist_ok=True)
    if NS._exe("gitleaks"):
        gl, est_gl, _ = NS._gitleaks(p, tmp)
        comprueba(".director: gitleaks real solo da el de fuera", bool(gl) and all(x.startswith("pago.py") for x in donde(gl)),
                  f"{est_gl} {donde(gl)}")
    else:
        print("--  gitleaks no instalado: caso real saltado")
    # OSV y Semgrep con el ejecutable simulado (los reales necesitan red)
    vistos: list[list[str]] = []

    def osv_falso(rutas):
        def correr(cmd, **k):
            vistos.append(cmd)
            return 1, json.dumps({"results": [{"source": {"path": str(p / r)}, "packages": [
                {"package": {"name": "x", "version": "1"}, "vulnerabilities": [{"id": "CVE-1"}]}]} for r in rutas]}), ""
        return correr
    exe, correr_real = NS._exe, NS._correr
    try:
        NS._exe = lambda n: n
        NS._correr = osv_falso([".director/requirements.txt", "requirements.txt"])
        comprueba(".director: osv solo da el de fuera", donde(NS._osv(p)[0]) == ["requirements.txt"])
        NS._correr = osv_falso([".director/requirements.txt"])
        comprueba(".director: osv con solo avisos de dentro queda OK, no ERROR", NS._osv(p)[1] == "OK", NS._osv(p)[1])
        vistos.clear()
        NS._correr = lambda cmd, **k: (vistos.append(cmd), (0, '{"results": [], "errors": []}', ""))[1]
        NS._semgrep(p)
        comprueba(".director: semgrep lo recibe excluido", bool(vistos) and vistos[0][vistos[0].index("--exclude") + 1] == ".director")
    finally:
        NS._exe, NS._correr = exe, correr_real


def main() -> int:
    base = Path(tempfile.mkdtemp(prefix="nova_seg_puerta_"))
    viejo_salida = NS.SALIDA_BASE
    reales = {n: getattr(NS, n) for n in ("_auditoria_base", "_semgrep", "_osv", "_gitleaks")}  # antes de falsearlos
    try:
        prueba_niveles(base)
        prueba_puerta(base)
        prueba_regla_cero(base)
        prueba_informe_y_max(base)
        prueba_verificador(base)
        prueba_rutas_y_fuera(base)
        prueba_salta_director(base, reales)
    finally:
        NS.SALIDA_BASE = viejo_salida
        shutil.rmtree(base, ignore_errors=True)
    print(f"{TOTAL - FALLOS}/{TOTAL} comprobaciones bien" + ("" if not FALLOS else f" · {FALLOS} MAL"))
    return 1 if FALLOS else 0


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
