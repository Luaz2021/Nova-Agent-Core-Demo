"""14/12 (QA en niveles, fase 3): QA NIVEL 3 = informe de comprobacion por listas, con pruebas obligatorias.

Las listas viven en listas/<tipo>.md (tabla `| id | nivel | punto | como | prueba |`). El qa.json del proyecto dice cuales
aplican ("listas": [...]; si falta se deducen de "plataformas"). `generar` escribe QA_N3_<fecha>.md con TODOS los ids en
PENDIENTE; quien prueba lo rellena (OK + prueba / FALLA + que falla / NO APLICA + motivo) y `validar` comprueba que no
falte nada y que cada OK traiga una prueba real y de HOY. Uso:
  python nivel3.py --proyecto P                      genera el informe
  python nivel3.py --proyecto P --validar [--informe X]   valida (por defecto el QA_N3_*.md mas reciente)
  --json para salida JSON. Codigos: 0 OK, 1 CON_FALLOS, 2 INCOMPLETO/estructura mala, 3 config invalida.
Carpeta de listas: parametro `listas_dir` > variable NOVA_QA_LISTAS > <esta carpeta>\\listas.
15/12 (A5): `--auto` elige el ejecutor POR PLATAFORMA segun las listas (n3/integracion.py): web -> Playwright (a11y,
rendimiento, capturas, recorrido, flujos movil/escritorio); app_flet -> Flet en modo web; movil -> adb + Maestro (nunca
arranca emuladores; sin dispositivo = "no cubierto") e iOS solo por CI macOS; escritorio -> pywinauto."""
import argparse
import datetime as dt
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RE_ID = re.compile(r"^[A-Z]{2,4}-\d{2}$")
RE_INFORME = re.compile(r"^QA_N3_\d{4}-\d{2}-\d{2}\.md$")
PRUEBAS = ("captura", "salida", "archivo")
ESTADOS = ("OK", "FALLA", "NO APLICA")
EXT_IMG = (".png", ".jpg", ".jpeg", ".webp")
MIN_TEXTO = 10
PLAT_A_LISTA = {"flet": "app_flet", "web": "web", "backend": "api_backend", "android": "movil", "ios": "movil", "expo": "movil",
                "escritorio": "escritorio"}
_QA = None


class ErrorConfig(Exception):
    """Config invalida (qa.json ausente o ilegible, lista inexistente...). Sale con codigo 3."""


def _qa():
    """qa.py por ruta (no se modifica): raiz_de, carpeta_qa, buscar_qa_json, nombre_proyecto."""
    global _QA
    if _QA is None:
        spec = importlib.util.spec_from_file_location("nova_qa_n3", AQUI / "qa.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _QA = mod
    return _QA


def _integracion():
    """n3/integracion.py (herramientas web/backend con el entorno qa-n3), cargado por ruta."""
    spec = importlib.util.spec_from_file_location("nova_n3_integracion", AQUI / "n3" / "integracion.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------------------------------------ proyecto y listas
def resolver_raiz(proyecto) -> Path:
    p = Path(str(proyecto))
    if not p.is_dir():
        raise ErrorConfig(f"el proyecto no existe o no es una carpeta: {proyecto}")
    return _qa().raiz_de(p) or p.resolve()


def _cfg(raiz: Path) -> dict:
    ruta = _qa().buscar_qa_json(raiz)
    if not ruta:
        raise ErrorConfig(f"el proyecto {raiz} no tiene qa.json (ver QA_JSON.md)")
    try:
        d = json.loads(ruta.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as ex:
        raise ErrorConfig(f"qa.json ilegible ({ruta}): {ex}")
    if not isinstance(d, dict):
        raise ErrorConfig(f"qa.json mal formado ({ruta}): debe ser un objeto")
    return d


def listas_del_proyecto(raiz: Path) -> tuple[list[str], list[str]]:
    """(nombres de listas, avisos). Declaradas en qa.json o deducidas de plataformas."""
    cfg = _cfg(raiz)
    avisos: list[str] = []
    declaradas = cfg.get("listas")
    if declaradas is not None:
        if not isinstance(declaradas, list) or not all(isinstance(x, str) and x.strip() for x in declaradas):
            raise ErrorConfig('"listas" del qa.json debe ser una lista de nombres, p. ej. ["app_flet", "api_backend"]')
        nombres = [x.strip() for x in declaradas]
    else:
        plats = cfg.get("plataformas") or []
        nombres = []
        for p in plats if isinstance(plats, list) else []:
            n = PLAT_A_LISTA.get(str(p).lower())
            if n and n not in nombres:
                nombres.append(n)
        if not nombres:
            raise ErrorConfig('el qa.json no declara "listas" ni tiene "plataformas" conocidas: no se sabe que lista aplica')
        avisos.append(f"el qa.json no declara \"listas\": se deducen de plataformas ({', '.join(nombres)}); "
                      f"conviene declararlas: \"listas\": {json.dumps(nombres)}")
    if not nombres:
        raise ErrorConfig('"listas" esta vacio en el qa.json')
    return nombres, avisos


def carpeta_listas(listas_dir=None) -> Path:
    return Path(str(listas_dir or os.environ.get("NOVA_QA_LISTAS") or (AQUI / "listas")))


def leer_lista(nombre: str, listas_dir=None) -> list[dict]:
    """Filas validas de listas/<nombre>.md. Lista inexistente = ErrorConfig."""
    ruta = carpeta_listas(listas_dir) / f"{nombre}.md"
    if not ruta.is_file():
        raise ErrorConfig(f"la lista '{nombre}' no existe ({ruta})")
    filas = []
    for linea in ruta.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        if not linea.strip().startswith("|"):
            continue
        c = [x.strip() for x in linea.strip().strip("|").split("|")]
        if len(c) < 5 or not RE_ID.match(c[0]) or c[1] not in ("1", "2", "3"):
            continue
        como, prueba = c[3], c[4].lower()
        if not como.lower().startswith(("auto:", "manual:")) or prueba not in PRUEBAS:
            continue
        filas.append({"id": c[0], "nivel": int(c[1]), "punto": c[2], "como": como, "prueba": prueba, "lista": nombre})
    if not filas:
        raise ErrorConfig(f"la lista '{nombre}' no tiene ninguna fila valida ({ruta})")
    return filas


def cargar_listas(raiz: Path, listas_dir=None) -> tuple[list[str], list[dict], list[str]]:
    nombres, avisos = listas_del_proyecto(raiz)
    filas: list[dict] = []
    vistos: dict[str, str] = {}
    for n in nombres:
        for f in leer_lista(n, listas_dir):
            if f["id"] in vistos:
                avisos.append(f"id repetido {f['id']} en '{n}' y '{vistos[f['id']]}': se usa la primera")
                continue
            vistos[f["id"]] = n
            filas.append(f)
    return nombres, filas, avisos


# ------------------------------------------------------------------------------------------------ generar
def _celda(t: str) -> str:
    return str(t).replace("|", "/").replace("\n", " ").strip()


def generar(proyecto, listas_dir=None, hoy: dt.date | None = None) -> dict:
    """Escribe QA_N3_<fecha>.md. Devuelve {"ruta", "creado", "avisos"}; si ya existe no lo sobrescribe."""
    raiz = resolver_raiz(proyecto)
    nombres, filas, avisos = cargar_listas(raiz, listas_dir)
    hoy = hoy or dt.date.today()
    carpeta = _qa().carpeta_qa(raiz)
    ruta = carpeta / f"QA_N3_{hoy.isoformat()}.md"
    if ruta.exists():
        avisos.append(f"ya existe {ruta.name} de hoy: no se sobrescribe (rellenalo o borralo a mano)")
        return {"ruta": str(ruta), "creado": False, "avisos": avisos}
    out = [f"# QA nivel 3: {_qa().nombre_proyecto(raiz)}", "",
           f"- Proyecto: {raiz}", f"- Fecha: {hoy.isoformat()}", f"- Listas: {', '.join(nombres)}", "",
           "## Como rellenarlo", "",
           "- Cambia `PENDIENTE` por `OK`, `FALLA` o `NO APLICA` en la columna estado. Nada puede quedar PENDIENTE.",
           "- **OK** + prueba: ruta de un archivo hecho HOY (captura .png/.jpg/.webp, salida, archivo) o `ver abajo` con una "
           "seccion `### <id>` y un bloque ``` con la salida pegada. La prueba pedida (captura/salida/archivo) debe cumplirse.",
           "- **FALLA** + que falla (minimo 10 caracteres). **NO APLICA** + motivo (minimo 10 caracteres).",
           "- Valida con: `python nivel3.py --proyecto \"" + str(raiz) + "\" --validar`.", ""]
    for n in nombres:
        out += [f"## Lista: {n}", "", "| id | punto | como | prueba pedida | estado | prueba / motivo |",
                "|---|---|---|---|---|---|"]
        for f in filas:
            if f["lista"] == n:
                out.append(f"| {f['id']} | {_celda(f['punto'])} | {_celda(f['como'])} | {f['prueba']} | PENDIENTE |  |")
        out.append("")
    out += ["## Pruebas pegadas", "", "(Una seccion `### <id>` con bloque ``` por cada `ver abajo`.)", ""]
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta.write_text("\n".join(out), encoding="utf-8")
    return {"ruta": str(ruta), "creado": True, "avisos": avisos}


# ------------------------------------------------------------------------------------------------ validar
def _informe_reciente(carpeta: Path) -> Path | None:
    cands = [p for p in carpeta.glob("QA_N3_*.md") if RE_INFORME.match(p.name)] if carpeta.is_dir() else []
    return max(cands, key=lambda p: (p.name, p.stat().st_mtime)) if cands else None


def _parsear_informe(texto: str) -> dict[str, dict]:
    filas: dict[str, dict] = {}
    for linea in texto.splitlines():
        if not linea.strip().startswith("|"):
            continue
        c = [x.strip() for x in linea.strip().strip("|").split("|")]
        if len(c) < 5 or not RE_ID.match(c[0]) or c[0] in filas:
            continue
        # columnas: id | punto | como | prueba pedida | estado | prueba / motivo (el motivo puede traer "|" escapados)
        filas[c[0]] = {"estado": c[4].strip().strip("*`").upper(), "prueba": "|".join(c[5:]).strip()}
    return filas


def _secciones(texto: str) -> dict[str, str]:
    """### <id> -> texto de la seccion."""
    res: dict[str, str] = {}
    partes = re.split(r"(?m)^###\s+(\S+)\s*$", texto)
    for i in range(1, len(partes) - 1, 2):
        res.setdefault(partes[i].strip("`*"), partes[i + 1])
    return res


def _bloque_con_contenido(seccion: str) -> bool:
    for m in re.finditer(r"```[^\n]*\n(.*?)```", seccion, re.S):
        if any(l.strip() for l in m.group(1).splitlines()):
            return True
    return False


def _es_de_hoy(p: Path, hoy: dt.date) -> bool:
    return dt.date.fromtimestamp(p.stat().st_mtime) == hoy


def _resolver_ruta(txt: str, carpeta_informe: Path, raiz: Path) -> Path | None:
    txt = txt.strip().strip("`").strip()
    m = re.match(r'^!?\[[^\]]*\]\(([^)]+)\)$', txt)  # ![alt](ruta)
    if m:
        txt = m.group(1).strip()
    txt = txt.strip('"\'')
    if not txt:
        return None
    for base in (carpeta_informe, raiz):
        try:
            p = Path(txt) if os.path.isabs(txt) else base / txt
            if p.is_file():
                return p
        except (OSError, ValueError):
            continue
    return None


def _validar_prueba(id_: str, pedida: str, prueba: str, secciones: dict[str, str], carpeta: Path, raiz: Path,
                    hoy: dt.date) -> str | None:
    """None si vale; si no, el motivo."""
    if not prueba.strip():
        return "OK sin prueba"
    abajo = bool(re.match(r"(?i)^`?ver abajo`?\b", prueba.strip()))
    if abajo:
        if pedida in ("captura", "archivo"):
            return f"la prueba pedida es {pedida}: 'ver abajo' no vale, indica la ruta del archivo"
        if not _bloque_con_contenido(secciones.get(id_, "")):
            return f"'ver abajo' pero falta la seccion '### {id_}' con un bloque ``` no vacio"
        return None
    p = _resolver_ruta(prueba, carpeta, raiz)
    if p is None:
        return f"la prueba '{prueba[:80]}' no es un archivo que exista"
    if pedida == "captura" and p.suffix.lower() not in EXT_IMG:
        return f"la prueba pedida es una captura (.png/.jpg/.jpeg/.webp) y '{p.name}' no lo es"
    if not _es_de_hoy(p, hoy):
        return f"'{p.name}' no es de hoy (modificado {dt.date.fromtimestamp(p.stat().st_mtime).isoformat()}): prueba antigua"
    return None


def avisos_plan(raiz: Path, carpeta: Path) -> list[str]:
    """24/12: pruebas decididas en el «Plan de pruebas» del anteproyecto que no estan hechas (o su informe). SOLO avisa:
    no cambia el veredicto. Sin anteproyecto, sin apartado o si algo falla: nada."""
    try:
        d = str(AQUI.parent / "construccion")
        if d not in sys.path:
            sys.path.append(d)
        import anteproyecto
        import plan_pruebas

        doc = anteproyecto.ruta_doc(raiz)
        return plan_pruebas.pendientes(doc.read_text(encoding="utf-8-sig", errors="replace"), raiz, carpeta) if doc else []
    except Exception:  # noqa: BLE001
        return []


def validar(proyecto, informe=None, listas_dir=None, hoy: dt.date | None = None) -> dict:
    raiz = resolver_raiz(proyecto)
    hoy = hoy or dt.date.today()
    nombres, filas, avisos = cargar_listas(raiz, listas_dir)
    carpeta = _qa().carpeta_qa(raiz)
    avisos += avisos_plan(raiz, carpeta)
    ruta = Path(str(informe)) if informe else _informe_reciente(carpeta)
    res = {"ok_estructura": False, "veredicto": "INCOMPLETO", "problemas": [], "fallos": [], "informe": str(ruta or ""),
           "avisos": avisos}
    if not ruta or not ruta.is_file():
        res["problemas"].append(f"no hay informe QA_N3_*.md en {carpeta}: generalo con `nivel3.py --proyecto ...`")
        return res
    texto = ruta.read_text(encoding="utf-8-sig", errors="replace")
    en_informe = _parsear_informe(texto)
    secciones = _secciones(texto)
    problemas: list[str] = []
    esperados = {f["id"]: f for f in filas}
    for id_ in esperados:
        if id_ not in en_informe:
            problemas.append(f"{id_}: falta en el informe")
    for id_ in en_informe:
        if id_ not in esperados:
            avisos.append(f"{id_}: esta en el informe pero no en las listas del proyecto (inventado o de otra lista)")
    for id_, f in esperados.items():
        r = en_informe.get(id_)
        if not r:
            continue
        est, prueba = r["estado"], r["prueba"]
        if est in ("", "PENDIENTE"):
            problemas.append(f"{id_}: sigue PENDIENTE")
        elif est not in ESTADOS:
            problemas.append(f"{id_}: estado '{est}' no valido (OK | FALLA | NO APLICA)")
        elif est == "OK":
            m = _validar_prueba(id_, f["prueba"], prueba, secciones, ruta.parent, raiz, hoy)
            if m:
                problemas.append(f"{id_}: {m}")
        else:
            if len(prueba.strip()) < MIN_TEXTO:
                problemas.append(f"{id_}: {est} necesita un texto de al menos {MIN_TEXTO} caracteres (que falla / motivo)")
            if est == "FALLA":
                res["fallos"].append(id_)
    # 14/12 (fase 3b): resultados de las herramientas n3 de HOY (nivel3 --auto). Fallan o no se ejecutaron -> no hay OK.
    try:
        integ = _integracion()
        auto, aviso_auto = integ.leer_resultado(carpeta, hoy)
        if auto is None:
            # El usuario 14/12: si al proyecto le toca alguna herramienta n3 (web / api_backend), sin --auto de hoy no hay QA final OK;
            # si no le toca ninguna, no se exige nada.
            if integ.aplica(nombres):
                problemas.append(f"n3: {aviso_auto}")
        else:
            p_n3, f_n3 = integ.juzgar(auto)
            problemas += p_n3
            res["fallos"] += [x for x in f_n3 if x not in res["fallos"]]
    except Exception as ex:  # noqa: BLE001 - la puerta nunca revienta por n3
        problemas.append(f"n3: no se pudo leer el resultado de las herramientas ({ex})")
    res["problemas"] = problemas
    res["ok_estructura"] = not problemas
    if problemas:
        res["veredicto"] = "INCOMPLETO"
    elif res["fallos"]:
        res["veredicto"] = "CON_FALLOS"
    else:
        res["veredicto"] = "OK"
    return res


def auto_n3(proyecto, listas_dir=None, solo=None, saltar=None, tope=1800, hoy=None, **kw) -> dict:
    """Ejecuta las herramientas n3 que tocan (segun listas) y las suma al informe QA_N3 de hoy si existe."""
    raiz = resolver_raiz(proyecto)
    nombres, avisos = listas_del_proyecto(raiz)
    carpeta = _qa().carpeta_qa(raiz)
    integ = _integracion()
    hoy = hoy or dt.date.today()
    r = integ.ejecutar(raiz, nombres, _cfg(raiz), carpeta, hoy=hoy, solo=solo, saltar=saltar, tope=tope, **kw)
    inf = carpeta / f"QA_N3_{hoy.isoformat()}.md"
    if inf.is_file():
        integ.anadir_a_informe(inf, r)
    else:
        r["avisos"].append("no hay QA_N3 de hoy: genera el informe con `nivel3 --proyecto ...` y repite --auto para sumarlo")
    return r


# ------------------------------------------------------------------------------------------------ CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="nivel3.py", description="QA nivel 3: informe por listas con pruebas.")
    ap.add_argument("--proyecto", required=True, help="carpeta del proyecto")
    ap.add_argument("--validar", action="store_true", help="validar el informe en vez de generarlo")
    ap.add_argument("--informe", help="informe a validar (por defecto el QA_N3_*.md mas reciente)")
    ap.add_argument("--listas", help="carpeta de listas (por defecto NOVA_QA_LISTAS o ./listas)")
    ap.add_argument("--json", action="store_true", help="salida en JSON")
    ap.add_argument("--auto", action="store_true",
                    help="ejecutar las herramientas n3 que tocan por plataforma (web, backend, Flet web, Android, escritorio; "
                         "iOS = no cubierto) y sumarlas al informe/puerta")
    ap.add_argument("--solo", default="", help="con --auto: solo estas herramientas (a11y,rendimiento,capturas,recorrido,flujos,flet_web,android,"
                         "escritorio,contrato,endpoints,carga,semgrep,gitleaks,osv-scanner)")
    ap.add_argument("--saltar", default="", help="con --auto: herramientas a saltar (quedan NO EJECUTADA)")
    ap.add_argument("--tope", type=int, default=1800, help="con --auto: segundos maximos por herramienta")
    a = ap.parse_args(argv)
    try:
        if a.auto:
            r = auto_n3(a.proyecto, a.listas, solo=a.solo.split(","), saltar=a.saltar.split(","), tope=a.tope)
            malos = [h for h in r["herramientas"] if h["estado"] != "OK"]
            if a.json:
                print(json.dumps(r, ensure_ascii=False, indent=2))
            else:
                print(f"QA NIVEL 3 (herramientas n3): {'OK' if not malos and r['herramientas'] else 'SIN OK'}")
                if r.get("plataformas"):
                    print(f"  plataformas: {', '.join(r['plataformas'])}")
                for x in r["avisos"]:
                    print(f"  aviso: {x}")
                for h in r["herramientas"]:
                    print(f"  {h['nombre']}: {h['estado']}" + (f" ({h['motivo']})" if h["motivo"] else ""))
                if not r["herramientas"]:
                    print("  (ninguna herramienta n3 aplica a las listas de este proyecto)")
            if any(h["estado"] == "FALLA" for h in r["herramientas"]):
                return 1
            return 2 if malos else 0
        if a.validar:
            r = validar(a.proyecto, a.informe, a.listas)
            code = {"OK": 0, "CON_FALLOS": 1}.get(r["veredicto"], 2)
            if a.json:
                print(json.dumps(r, ensure_ascii=False, indent=2))
            else:
                print(f"QA NIVEL 3: {r['veredicto']}  ({r['informe']})")
                for x in r["avisos"]:
                    print(f"  aviso: {x}")
                for x in r["problemas"]:
                    print(f"  problema: {x}")
                if r["fallos"]:
                    print(f"  fallan: {', '.join(r['fallos'])}")
            return code
        r = generar(a.proyecto, a.listas)
        if a.json:
            print(json.dumps(r, ensure_ascii=False, indent=2))
        else:
            print(("Informe generado: " if r["creado"] else "Ya existia (no se sobrescribe): ") + r["ruta"])
            for x in r["avisos"]:
                print(f"  aviso: {x}")
        return 0
    except ErrorConfig as ex:
        if a.json:
            print(json.dumps({"error": str(ex)}, ensure_ascii=False))
        else:
            print(f"Config invalida: {ex}")
        return 3


if __name__ == "__main__":
    sys.exit(main())
