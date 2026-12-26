#!/usr/bin/env python3
"""nova_sesion.py - registro de sesiones de agentes en proyectos reales.

Cada agente (Nova del usuario, Claude, Nova del companero...) deja UN archivo por sesion en coordinacion/sesiones/.
El commit queda limpio: el registro vive en esos archivos, no en el mensaje ni en git notes.

Solo biblioteca estandar + git por subprocess. Copiable tal cual a `tools/nova_sesion.py` de un repo (CI sin el arnes).

  iniciar <ruta>                      guarda el commit de inicio y resume estado, sesiones y cambios sin registrar
  cerrar  <ruta> --agente A --modelo M --rol R --resumen T [--tests T] [--pendiente T]
  fase    <ruta> --nombre F           resume las sesiones abiertas en ESTADO.md y las archiva
  revisar <ruta> [--base RAMA | --staged]   diff contra el bloque ```nova-zonas``` del PLANO.md; exit 1 si hay delicadas sin
                                      declarar. --staged (pre-commit): solo lo preparado, sesion incluida. Cuentan tambien las
                                      zonas del PLANO de partida: quitar una zona y tocarla en el mismo cambio no la libra

Bloque de zonas en PLANO.md (una regla por linea; # comentarios):
  ```nova-zonas
  delicada: src/auth/**
  permitido: src/**
  ```
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROJO = "\033[31m"
FIN = "\033[0m"
LIMITE_COMMITS = 200


# ------------------------------------------------------------------------------------------------ git
def git(args: list[str], cwd: Path) -> tuple[int, str]:
    try:
        p = subprocess.run(
            ["git", "-c", "core.quotepath=off", *args],
            cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        return p.returncode, p.stdout
    except Exception as e:  # git no instalado, ruta inexistente...
        return 127, str(e)


def raiz_git(ruta: Path) -> Path | None:
    rc, out = git(["rev-parse", "--show-toplevel"], ruta)
    return Path(out.strip()) if rc == 0 and out.strip() else None


def head(ruta: Path) -> str:
    rc, out = git(["rev-parse", "HEAD"], ruta)
    return out.strip() if rc == 0 else ""


# ------------------------------------------------------------------------------------------------ rutas
def resolver(ruta: str | Path) -> tuple[Path, Path]:
    """-> (proyecto, coordinacion). Con 2_versiones: <ruta>/2_versiones/coordinacion.
    Repo git sin esa estructura: <raiz del repo>/coordinacion. Sin git: <ruta>/coordinacion."""
    r = Path(ruta).resolve()
    if (r / "2_versiones").is_dir():
        return r, r / "2_versiones" / "coordinacion"
    raiz = raiz_git(r)
    if raiz is not None:
        raiz = raiz.resolve()
        if (raiz / "2_versiones").is_dir():
            return raiz, raiz / "2_versiones" / "coordinacion"
        return raiz, raiz / "coordinacion"
    return r, r / "coordinacion"


def buscar(nombre: str, proyecto: Path, coord: Path) -> Path | None:
    for d in (proyecto, coord):
        p = d / nombre
        if p.is_file():
            return p
    return None


def archivo_estado_local(proyecto: Path, coord: Path) -> Path:
    rc, out = git(["rev-parse", "--absolute-git-dir"], proyecto)
    if rc == 0 and out.strip():
        return Path(out.strip()) / "nova_sesion_estado.json"
    return coord / ".nova_sesion_estado.json"


def leer_json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def escribir_json(p: Path, d: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, indent=1), encoding="utf-8")


def rel(p: Path, base: Path) -> str:
    try:
        return p.resolve().relative_to(base.resolve()).as_posix()
    except Exception:
        return p.as_posix()


# ------------------------------------------------------------------------------------------------ zonas
def glob_a_regex(g: str) -> re.Pattern:
    g = g.strip().replace("\\", "/")
    while g.startswith("./"):
        g = g[2:]
    if g.endswith("/"):
        g += "**"
    out, i = "", 0
    while i < len(g):
        if g.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif g.startswith("**", i):
            out += ".*"
            i += 2
        elif g[i] == "*":
            out += "[^/]*"
            i += 1
        elif g[i] == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(g[i])
            i += 1
    return re.compile("^" + out + "$")


def coincide(glob: str, ruta: str) -> bool:
    rx = glob_a_regex(glob)
    ruta = ruta.replace("\\", "/")
    if rx.match(ruta):
        return True
    return "/" not in glob.strip("/") and bool(rx.match(ruta.rsplit("/", 1)[-1]))


def leer_zonas(plano: Path | None) -> tuple[list[str], list[str]]:
    delicadas: list[str] = []
    permitidas: list[str] = []
    if not plano:
        return delicadas, permitidas
    return zonas_de_texto(plano.read_text(encoding="utf-8", errors="replace"))


def zonas_de_texto(texto: str) -> tuple[list[str], list[str]]:
    delicadas: list[str] = []
    permitidas: list[str] = []
    for m in re.finditer(r"```nova-zonas[^\n]*\n(.*?)```", texto, re.S):
        for linea in m.group(1).splitlines():
            linea = linea.split("#", 1)[0].strip()
            if ":" not in linea:
                continue
            clave, _, valor = linea.partition(":")
            clave, valor = clave.strip().lower(), valor.strip()
            if not valor:
                continue
            if clave == "delicada":
                delicadas.append(valor)
            elif clave == "permitido":
                permitidas.append(valor)
    return delicadas, permitidas


def delicadas_en(ref: str, proyecto: Path, coord: Path) -> list[str]:
    """Zonas delicadas del PLANO.md tal como estaba en `ref` (un commit; ':' = lo preparado en el indice)."""
    for d in (proyecto, coord):
        rc, out = git(["show", f"{ref.rstrip(':')}:./{rel(d / 'PLANO.md', proyecto)}"], proyecto)
        if rc == 0:
            return zonas_de_texto(out)[0]
    return []


def declarada(ruta: str, texto: str) -> bool:
    """La ruta exacta figura en el texto (`src/a.js` no vale para `src/a`, ni `otro/src/a.js` para `src/a.js`)."""
    return bool(re.search(r"(?<![\w./-])(?:\./)?" + re.escape(ruta) + r"(?![\w/-]|\.\w)", texto))


def es_delicada(ruta: str, delicadas: list[str]) -> bool:
    return any(coincide(g, ruta) for g in delicadas)


# ------------------------------------------------------------------------------------------------ sesiones
def dir_sesiones(coord: Path) -> Path:
    return coord / "sesiones"


def archivos_sesion(coord: Path, incluir_archivo: bool = False) -> list[Path]:
    d = dir_sesiones(coord)
    if not d.is_dir():
        return []
    if incluir_archivo:
        return sorted(d.rglob("*.md"))
    return sorted(p for p in d.glob("*.md") if p.is_file())


def hashes_registrados(coord: Path) -> set[str]:
    hs: set[str] = set()
    for p in archivos_sesion(coord, incluir_archivo=True):
        try:
            hs.update(re.findall(r"\b[0-9a-f]{7,40}\b", p.read_text(encoding="utf-8", errors="replace")))
        except Exception:
            pass
    return hs


def hash_registrado(h: str, registrados: set[str]) -> bool:
    return any(r.startswith(h) or h.startswith(r) for r in registrados)


def campo(texto: str, nombre: str) -> str:
    m = re.search(r"\*\*" + nombre + r":\*\*\s*(.*)", texto)
    return m.group(1).strip() if m else ""


def resumen_de(texto: str) -> str:
    m = re.search(r"^## Resumen\s*\n+(.*?)(?:\n\s*\n|\n## |\Z)", texto, re.S | re.M)
    return " ".join(m.group(1).split()) if m else ""


def info_sesion(p: Path) -> dict:
    t = p.read_text(encoding="utf-8", errors="replace")
    return {"archivo": p.name, "agente": campo(t, "Agente"), "modelo": campo(t, "Modelo"),
            "rol": campo(t, "Rol"), "resumen": resumen_de(t),
            "tests_no": "TESTS: NO EJECUTADOS" in t}


def slug(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", s.strip()).strip("-")
    return s or "agente"


# ------------------------------------------------------------------------------------------------ commits
def commits_desde(proyecto: Path, base: str, limite: int = LIMITE_COMMITS) -> list[dict]:
    rango = [f"{base}..HEAD"] if base else ["-n", str(limite)]
    rc, out = git(["log", *rango, "--date=short", "--relative", "--no-renames", "--name-only",
                   "--format=%x01%h|%an|%ad|%s", "--", "."], proyecto)
    if rc != 0:
        return []
    res = []
    for bloque in out.split("\x01")[1:]:
        lineas = bloque.splitlines()
        h, autor, fecha, *msg = lineas[0].split("|", 3)
        res.append({"hash": h, "autor": autor, "fecha": fecha, "msg": msg[0] if msg else "",
                    "archivos": [x.strip() for x in lineas[1:] if x.strip()]})
    return res


def sin_registrar(proyecto: Path, coord: Path, estado: Path | None) -> list[dict]:
    base = ultima_fase_commit(estado, proyecto)
    registrados = hashes_registrados(coord)
    crel = rel(coord, proyecto)
    res = []
    for c in commits_desde(proyecto, base):
        if not c["archivos"]:
            continue  # merges
        if all(a.startswith(crel + "/") for a in c["archivos"]):
            continue  # solo registro de coordinacion
        if not hash_registrado(c["hash"], registrados):
            res.append(c)
    return res


def ultima_fase_commit(estado: Path | None, proyecto: Path) -> str:
    if not estado or not estado.is_file():
        return ""
    hs = re.findall(r"commit-fase:\s*([0-9a-f]{7,40})", estado.read_text(encoding="utf-8", errors="replace"))
    for h in reversed(hs):
        rc, _ = git(["cat-file", "-e", h + "^{commit}"], proyecto)
        if rc == 0:
            return h
    return ""


def cambios_sin_commit(proyecto: Path, coord: Path) -> list[str]:
    archivos: set[str] = set()
    rc, out = git(["diff", "--no-renames", "--name-only", "--relative", "HEAD", "--", "."], proyecto)
    if rc == 0:
        archivos.update(x.strip() for x in out.splitlines() if x.strip())
    else:  # repo sin commits: lo que haya en el indice
        rc, out = git(["diff", "--name-only", "--relative", "--cached", "--", "."], proyecto)
        archivos.update(x.strip() for x in out.splitlines() if x.strip())
    rc, out = git(["ls-files", "--others", "--exclude-standard"], proyecto)
    if rc == 0:
        archivos.update(x.strip() for x in out.splitlines() if x.strip())
    sesiones = rel(dir_sesiones(coord), proyecto) + "/"
    return sorted(a for a in archivos if not a.startswith(sesiones))


# ------------------------------------------------------------------------------------------------ ESTADO
def fases_de_estado(estado: Path | None) -> list[str]:
    if not estado or not estado.is_file():
        return []
    t = estado.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"^## Fases[^\n]*\n(.*?)(?=^## |\Z)", t, re.S | re.M)
    if not m:
        return []
    return [l.rstrip() for l in m.group(1).splitlines() if re.match(r"\s*[-*]\s*\[[ xX~]\]", l)]


def ultima_fase_nombre(estado: Path | None) -> str:
    """Nombre de la ultima fase cerrada con `fase` (cabecera '### Fase: <nombre> (fecha) - commit-fase: ...')."""
    if not estado or not estado.is_file():
        return ""
    ms = re.findall(r"^###\s*Fase:\s*(.+?)\s*\(\d{4}-\d{2}-\d{2}\)", estado.read_text(encoding="utf-8", errors="replace"), re.M)
    return ms[-1] if ms else ""


# ------------------------------------------------------------------------------------------------ comandos
def color(txt: str) -> str:
    return f"{ROJO}{txt}{FIN}" if sys.stdout.isatty() else txt


def cmd_iniciar(a) -> int:
    proyecto, coord = resolver(a.ruta)
    estado = buscar("ESTADO.md", proyecto, coord)
    plano = buscar("PLANO.md", proyecto, coord)
    delicadas, _ = leer_zonas(plano)
    h = head(proyecto)
    escribir_json(archivo_estado_local(proyecto, coord),
                  {"inicio": h, "fecha": _dt.datetime.now().isoformat(timespec="minutes")})
    p = print
    p(f"== NOVA SESION: {proyecto.name} (inicio en {h[:7] or 'sin commits'}) ==")
    if not plano:
        p("AVISO: no hay PLANO.md. Pide al usuario o al orquestador que lo escriba antes de tocar nada.")
    if not estado:
        p("AVISO: no hay ESTADO.md.")
    n_ab = len(archivos_sesion(coord))  # 19/12: de un vistazo, cuantas sesiones siguen abiertas y la ultima fase cerrada
    p(f"Sesiones abiertas (sin archivar en una fase): {n_ab} | ultima fase cerrada: {ultima_fase_nombre(estado) or '(ninguna)'}")
    p("\n-- FASES (ESTADO.md) --")
    fases = fases_de_estado(estado)
    p("\n".join(fases) if fases else "(sin fases anotadas)")
    p("\n-- ULTIMAS 3 SESIONES --")
    ses = archivos_sesion(coord)[-3:]
    if not ses:
        p("(ninguna sesion registrada)")
    for s in ses:
        i = info_sesion(s)
        extra = "  [TESTS NO EJECUTADOS]" if i["tests_no"] else ""
        p(f"* {i['archivo']} | {i['agente']} / {i['modelo']} / {i['rol']}{extra}\n    {i['resumen'][:220]}")
    p("\n-- CAMBIOS SIN REGISTRAR --")
    sr = sin_registrar(proyecto, coord, estado)
    if not sr:
        p("(ninguno: todos los commits figuran en alguna sesion)")
    for c in sr:
        tocadas = [x for x in c["archivos"] if es_delicada(x, delicadas)]
        marca = color("  [DELICADA]") if tocadas else ""
        p(f"* {c['hash']} {c['fecha']} {c['autor']}: {c['msg']}{marca}")
        p("    archivos: " + ", ".join(c["archivos"][:8]) + (" ..." if len(c["archivos"]) > 8 else ""))
        for t in tocadas:
            p(color(f"    DELICADA: {t}"))
    if sr:
        p("\nAtencion: estos commits no tienen sesion. Reviselos antes de construir encima.")
    return 0


def cmd_cerrar(a) -> int:
    proyecto, coord = resolver(a.ruta)
    plano = buscar("PLANO.md", proyecto, coord)
    estado = buscar("ESTADO.md", proyecto, coord)
    delicadas, _ = leer_zonas(plano)
    est_local = archivo_estado_local(proyecto, coord)
    inicio = leer_json(est_local).get("inicio", "")
    delicadas += delicadas_en(inicio or "HEAD", proyecto, coord)
    if inicio:
        commits = commits_desde(proyecto, inicio)
        nota = ""
    else:
        commits = sin_registrar(proyecto, coord, estado)
        nota = "(no se ejecuto `iniciar`: se listan los commits sin registrar)"
    archivos: list[str] = []
    for c in commits:
        for f in c["archivos"]:
            if f not in archivos:
                archivos.append(f)
    for f in cambios_sin_commit(proyecto, coord):
        if f not in archivos:
            archivos.append(f)
    tocadas = [f for f in archivos if es_delicada(f, delicadas)]
    ahora = _dt.datetime.now()
    d = dir_sesiones(coord)
    d.mkdir(parents=True, exist_ok=True)
    base = f"{ahora:%Y-%m-%d_%H%M}_{slug(a.agente)}"
    destino, n = d / f"{base}.md", 2
    while destino.exists():
        destino = d / f"{base}-{n}.md"
        n += 1
    L = [f"# Sesion {ahora:%Y-%m-%d %H:%M} - {a.agente}", "",
         f"- **Agente:** {a.agente}", f"- **Modelo:** {a.modelo}", f"- **Rol:** {a.rol}",
         f"- **Fecha:** {ahora:%Y-%m-%d %H:%M}", "", "## Resumen", "", a.resumen.strip(), "",
         "## Commits de la sesion", ""]
    L += [f"- `{c['hash']}` {c['msg']}" for c in commits] or ["- (ninguno)"]
    if nota:
        L += ["", nota]
    L += ["", "## Archivos tocados", ""]
    L += [f"- `{f}`" for f in archivos] or ["- (ninguno)"]
    L += ["", "## Zonas delicadas tocadas", ""]
    L += [f"- `{f}`" for f in tocadas] or ["- Ninguna"]
    L += ["", "## Tests", ""]
    L += [a.tests.strip()] if a.tests and a.tests.strip() else ["# TESTS: NO EJECUTADOS"]
    L += ["", "## Pendiente", "", (a.pendiente or "Nada").strip(), ""]
    destino.write_text("\n".join(L), encoding="utf-8")
    escribir_json(est_local, {"inicio": head(proyecto), "fecha": ahora.isoformat(timespec="minutes")})
    print(f"Sesion escrita: {destino}")
    if tocadas:
        print(color("Zonas delicadas tocadas: " + ", ".join(tocadas)))
    if not (a.tests and a.tests.strip()):
        print("TESTS: NO EJECUTADOS")
    return 0


def cmd_fase(a) -> int:
    proyecto, coord = resolver(a.ruta)
    ses = archivos_sesion(coord)
    estado = buscar("ESTADO.md", proyecto, coord) or (proyecto / "ESTADO.md")
    if estado.is_file():
        t = estado.read_text(encoding="utf-8", errors="replace")
    else:
        t = "# ESTADO\n\n## Fases\n\n## Resumen de sesiones archivadas\n"
    hoy = _dt.date.today().isoformat()
    lineas = [f"### Fase: {a.nombre} ({hoy}) - commit-fase: {head(proyecto) or 'ninguno'}", ""]
    for s in ses:
        i = info_sesion(s)
        lineas.append(f"- {i['archivo']} ({i['agente']}/{i['modelo']}/{i['rol']}): {i['resumen'][:200]}"
                      + (" [SIN TESTS]" if i["tests_no"] else ""))
    if not ses:
        lineas.append("- (sin sesiones abiertas)")
    bloque = "\n".join(lineas) + "\n"
    if re.search(r"^## Resumen de sesiones archivadas", t, re.M):
        t = t.rstrip("\n") + "\n\n" + bloque
    else:
        t = t.rstrip("\n") + "\n\n## Resumen de sesiones archivadas\n\n" + bloque
    # marcar la fase como hecha si figura en la lista
    t = re.sub(r"^(\s*[-*]\s*)\[[ ~]\](\s.*" + re.escape(a.nombre) + r".*)$", r"\1[x]\2", t, count=1,
               flags=re.M | re.I)
    estado.write_text(t, encoding="utf-8")
    dest = dir_sesiones(coord) / "_archivo" / slug(a.nombre)
    dest.mkdir(parents=True, exist_ok=True)
    for s in ses:
        objetivo = dest / s.name
        if objetivo.exists():
            objetivo = dest / f"{s.stem}-dup{s.suffix}"
        s.replace(objetivo)
    print(f"Fase '{a.nombre}': {len(ses)} sesion(es) archivadas en {dest}; ESTADO.md actualizado.")
    return 0


def cmd_revisar(a) -> int:
    proyecto, coord = resolver(a.ruta)
    plano = buscar("PLANO.md", proyecto, coord)
    delicadas, permitidas = leer_zonas(plano)
    # --no-renames: sin eso, sacar un archivo de la zona solo ensena el nombre nuevo y se colaba (24/12)
    dif = ["diff", "--no-renames", "--name-only", "--relative"]
    cambiados: set[str] = set()
    partida = "HEAD"
    if a.base:
        rc, out = git(["merge-base", a.base, "HEAD"], proyecto)
        partida = out.strip() if rc == 0 and out.strip() else a.base
        rc, out = git([*dif, f"{a.base}...HEAD", "--", "."], proyecto)
        if rc != 0:
            print(f"ERROR: no se pudo comparar con la base '{a.base}'.")
            return 2
        cambiados.update(x.strip() for x in out.splitlines() if x.strip())
    if a.staged:
        rc, out = git([*dif, "--cached", "--", "."], proyecto)
        if rc != 0:
            print("ERROR: no se pudo leer lo preparado para el commit.")
            return 2
        delicadas = delicadas_en(":", proyecto, coord)
    else:
        rc, out = git([*dif, "HEAD", "--", "."], proyecto)
        if rc == 0:
            cambiados.update(x.strip() for x in out.splitlines() if x.strip())
        rc, out = git(["ls-files", "--others", "--exclude-standard"], proyecto)
    delicadas += delicadas_en(partida, proyecto, coord)
    if rc == 0:
        cambiados.update(x.strip() for x in out.splitlines() if x.strip())
    crel = rel(coord, proyecto)
    cambiados_l = sorted(cambiados)
    ses_cambiadas = [f for f in cambiados_l if f.startswith(crel + "/sesiones/") and f.endswith(".md")]
    declaradas = ""
    for f in ses_cambiadas:
        if a.staged:  # vale la sesion que entra en el commit, no la que esta solo en el disco
            rc, out = git(["show", f":./{f}"], proyecto)
            declaradas += out + "\n" if rc == 0 else ""
            continue
        try:
            declaradas += (proyecto / f).read_text(encoding="utf-8", errors="replace") + "\n"
        except Exception:
            pass
    deli = [f for f in cambiados_l if es_delicada(f, delicadas)]
    fuera = []
    if permitidas:
        fuera = [f for f in cambiados_l if f not in deli and not f.startswith(crel + "/")
                 and not any(coincide(g, f) for g in permitidas)]
    sin_declarar = [f for f in deli if not declarada(f, declaradas)]
    if not plano and not delicadas:
        print("AVISO: no hay PLANO.md; no hay zonas que comprobar.")
    print(f"Archivos cambiados: {len(cambiados_l)} | sesiones en el cambio: {len(ses_cambiadas)}")
    if deli:
        print("Zonas DELICADAS tocadas:")
        for f in deli:
            print(f"  - {f}" + ("" if f not in sin_declarar else "   <- SIN DECLARAR en ninguna sesion"))
    if fuera:
        print("Fuera de lo permitido (revisar):")
        for f in fuera:
            print(f"  - {f}")
    if sin_declarar:
        print("FALLO: hay zonas delicadas tocadas sin archivo de sesion que las declare "
              "(usa nova_sesion.py cerrar o el formato manual de AGENTS.md).")
        return 1
    print("OK")
    return 0


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description="Registro de sesiones de agentes en proyectos reales")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("iniciar"); s.add_argument("ruta"); s.set_defaults(f=cmd_iniciar)
    s = sub.add_parser("cerrar"); s.add_argument("ruta")
    s.add_argument("--agente", required=True); s.add_argument("--modelo", required=True)
    s.add_argument("--rol", required=True); s.add_argument("--resumen", required=True)
    s.add_argument("--tests", default=""); s.add_argument("--pendiente", default="")
    s.set_defaults(f=cmd_cerrar)
    s = sub.add_parser("fase"); s.add_argument("ruta"); s.add_argument("--nombre", required=True)
    s.set_defaults(f=cmd_fase)
    s = sub.add_parser("revisar"); s.add_argument("ruta"); s.add_argument("--base", default="")
    s.add_argument("--staged", action="store_true", help="solo lo preparado para el commit (pre-commit)")
    s.set_defaults(f=cmd_revisar)
    a = ap.parse_args(argv)
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
