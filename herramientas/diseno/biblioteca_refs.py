r"""
Biblioteca de referencias de Nova (crecimiento aditivo, sin reescribir).
Una ficha = un archivo en almacen\biblioteca_web\fichas\<id>.json.
Glosario efectivo = datos\glosario_efectos.json + datos\glosario_efectos.d\<id>.json.

Subcomandos:
  nueva <id>
  validar [<id> | --todas]
  efecto-nuevo <id>
  indice
  buscar [--sector X] [--tono Y] [--efecto Z] [--top 5]
  nota <id> <1-10> "comentario"
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

AQUI = Path(__file__).resolve().parent
AG = AQUI.parent.parent
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_]*$")
CAMPOS_OPCIONALES_NULOS = {"nota_usuario", "comentario_usuario"}
CAMPOS_IGNORAR_PLANTILLA = {"_leeme"}
CAMPOS_EFECTO = (
    "id",
    "nombre_es",
    "nombre_en",
    "categoria",
    "que_es",
    "como_se_reconoce",
    "como_se_hace",
    "ejemplo",
    "recetario",
)


@dataclass(frozen=True)
class Rutas:
    fichas: Path
    glosario: Path
    glosario_d: Path
    referencias: Path
    recetario: Path

    @classmethod
    def por_defecto(cls) -> "Rutas":
        bib = AG / "almacen" / "biblioteca_web"
        return cls(
            fichas=bib / "fichas",
            glosario=AQUI / "datos" / "glosario_efectos.json",
            glosario_d=AQUI / "datos" / "glosario_efectos.d",
            referencias=bib / "referencias" / "indice.json",
            recetario=bib / "recetario" / "indice.json",
        )


def _norm(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", str(texto or "").lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c)).strip()


def _validar_id(id_: str) -> str | None:
    if not ID_RE.match(id_ or ""):
        return f"ID invalido '{id_}': usa solo snake_case (a-z, 0-9, _)."
    return None


def _leer_json(ruta: Path) -> Any:
    return json.loads(ruta.read_text(encoding="utf-8"))


def _escribir_json(ruta: Path, datos: Any) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    texto = json.dumps(datos, ensure_ascii=False, indent=2) + "\n"
    ruta.write_text(texto, encoding="utf-8")


def cargar_glosario_efectivo(rutas: Rutas) -> tuple[dict[str, dict[str, Any]], list[str]]:
    efectos: dict[str, dict[str, Any]] = {}
    errores: list[str] = []

    if not rutas.glosario.is_file():
        return efectos, [f"No existe el glosario base: {rutas.glosario}"]
    try:
        base = _leer_json(rutas.glosario)
    except Exception as exc:
        return efectos, [f"Error leyendo {rutas.glosario}: {exc}"]

    for item in base.get("terminos", []):
        eid = item.get("id")
        if not eid:
            errores.append(f"Efecto sin id en {rutas.glosario.name}")
            continue
        if eid in efectos:
            errores.append(f"ID de efecto duplicado en glosario base: '{eid}'")
            continue
        efectos[eid] = item

    if rutas.glosario_d.is_dir():
        for archivo in sorted(rutas.glosario_d.glob("*.json")):
            if archivo.name.startswith("_"):
                continue
            try:
                item = _leer_json(archivo)
            except Exception as exc:
                errores.append(f"JSON invalido en {archivo.name}: {exc}")
                continue
            if not isinstance(item, dict):
                errores.append(f"{archivo.name} debe contener un objeto JSON (un efecto por archivo)")
                continue
            eid = item.get("id")
            if not eid:
                errores.append(f"Falta 'id' en {archivo.name}")
                continue
            if eid in efectos:
                errores.append(f"ID de efecto repetido '{eid}' en {archivo.name} (nunca se pisa)")
                continue
            efectos[eid] = item

    return efectos, errores


def cargar_recetario_ids(rutas: Rutas) -> tuple[set[str], list[str]]:
    if not rutas.recetario.is_file():
        return set(), [f"No existe el indice del recetario: {rutas.recetario}"]
    try:
        datos = _leer_json(rutas.recetario)
    except Exception as exc:
        return set(), [f"Error leyendo {rutas.recetario}: {exc}"]
    if not isinstance(datos, list):
        return set(), [f"Formato invalido en {rutas.recetario}: se esperaba una lista"]
    return {x["id"] for x in datos if isinstance(x, dict) and x.get("id")}, []


def cmd_nueva(id_: str, rutas: Rutas) -> int:
    err = _validar_id(id_)
    if err:
        print(f"[ERROR] {err}")
        return 1
    plantilla = rutas.fichas / "_plantilla.json"
    if not plantilla.is_file():
        print(f"[ERROR] No existe la plantilla: {plantilla}")
        return 1
    destino = rutas.fichas / f"{id_}.json"
    if destino.exists():
        print(f"[ERROR] La ficha '{id_}' ya existe: {destino}")
        return 1
    datos = _leer_json(plantilla)
    datos.pop("_leeme", None)
    datos["id"] = id_
    _escribir_json(destino, datos)
    print(f"[OK] Ficha creada: {destino}")
    return 0


def validar_ficha(
    ruta_ficha: Path,
    claves_plantilla: list[str],
    glosario: dict[str, dict[str, Any]],
    recetario_ids: set[str],
) -> list[str]:
    errores: list[str] = []
    try:
        ficha = _leer_json(ruta_ficha)
    except Exception as exc:
        return [f"JSON invalido: {exc}"]
    if not isinstance(ficha, dict):
        return ["La ficha debe ser un objeto JSON"]

    esperado = ruta_ficha.stem
    if ficha.get("id") != esperado:
        errores.append(f"id '{ficha.get('id')}' no coincide con el archivo '{esperado}.json'")

    for clave in claves_plantilla:
        if clave in CAMPOS_IGNORAR_PLANTILLA:
            continue
        if clave not in ficha:
            errores.append(f"Falta campo obligatorio '{clave}'")
            continue
        val = ficha[clave]
        if clave in CAMPOS_OPCIONALES_NULOS:
            continue
        if clave == "interna_no_publicar":
            if not isinstance(val, bool):
                errores.append("'interna_no_publicar' debe ser booleano")
            continue
        if val is None or (isinstance(val, (str, list, dict)) and len(val) == 0):
            if clave not in ("reglas_fijas", "disfraz", "tiempos"):
                errores.append(f"Campo obligatorio vacio: '{clave}'")

    efectos_lista = ficha.get("efectos")
    if isinstance(efectos_lista, list):
        for eid in efectos_lista:
            if eid not in glosario:
                errores.append(f"efectos[]: id '{eid}' no existe en el glosario efectivo")
            else:
                rec = glosario[eid].get("recetario")
                if rec and rec not in recetario_ids:
                    errores.append(f"efecto '{eid}' apunta a recetario inexistente: '{rec}'")

    tiempos = ficha.get("tiempos")
    if isinstance(tiempos, list):
        for idx, t in enumerate(tiempos):
            if not isinstance(t, dict):
                errores.append(f"tiempos[{idx}] debe ser un objeto")
                continue
            tef = t.get("efecto")
            if tef not in glosario:
                errores.append(f"tiempos[{idx}].efecto '{tef}' no existe en el glosario efectivo")
            f_ini = t.get("f_ini")
            f_fin = t.get("f_fin")
            dur = t.get("duracion_s")
            if f_ini is not None and f_fin is not None:
                if not isinstance(dur, (int, float)):
                    errores.append(f"tiempos[{idx}]: duracion_s invalida ({dur})")
                else:
                    esperada = (f_fin - f_ini) / 30.0
                    if abs(dur - esperada) > 0.02:
                        errores.append(
                            f"tiempos[{idx}] ({tef}): duracion_s={dur} != ({f_fin}-{f_ini})/30={esperada:.3f}"
                        )

    rec_ficha = ficha.get("recetario")
    if rec_ficha:
        recs = [rec_ficha] if isinstance(rec_ficha, str) else list(rec_ficha)
        for r in recs:
            if r not in recetario_ids:
                errores.append(f"recetario '{r}' no existe en recetario/indice.json")

    return errores


def cmd_validar(id_: str | None, todas: bool, rutas: Rutas) -> int:
    if not todas and not id_:
        print("[ERROR] Indica un <id> o usa --todas.")
        return 1

    glosario, err_glos = cargar_glosario_efectivo(rutas)
    recetario_ids, err_rec = cargar_recetario_ids(rutas)
    err_globales = err_glos + err_rec
    for eid, item in glosario.items():
        rec = item.get("recetario")
        if rec and rec not in recetario_ids:
            err_globales.append(f"Glosario '{eid}' referencia recetario inexistente: '{rec}'")
    if err_globales:
        for e in err_globales:
            print(f"[ERROR] {e}")
        return 1

    plantilla = rutas.fichas / "_plantilla.json"
    if not plantilla.is_file():
        print(f"[ERROR] No existe la plantilla: {plantilla}")
        return 1
    claves_plantilla = list(_leer_json(plantilla).keys())

    if todas:
        archivos = sorted(p for p in rutas.fichas.glob("*.json") if not p.name.startswith("_"))
        if not archivos:
            print("[AVISO] No hay fichas para validar.")
            return 0
    else:
        arch = rutas.fichas / f"{id_}.json"
        if not arch.is_file():
            print(f"[ERROR] No existe la ficha: {arch}")
            return 1
        archivos = [arch]

    fallos = 0
    for arch in archivos:
        errs = validar_ficha(arch, claves_plantilla, glosario, recetario_ids)
        if errs:
            fallos += 1
            print(f"[ERROR] {arch.stem}:")
            for e in errs:
                print(f"  - {e}")
        else:
            print(f"[OK] {arch.stem}")

    ok_n = len(archivos) - fallos
    print(f"Resumen: {ok_n}/{len(archivos)} fichas OK (glosario: {len(glosario)} efectos).")
    return 0 if fallos == 0 else 1


def cmd_efecto_nuevo(id_: str, rutas: Rutas) -> int:
    err = _validar_id(id_)
    if err:
        print(f"[ERROR] {err}")
        return 1
    glosario, err_glos = cargar_glosario_efectivo(rutas)
    if err_glos:
        for e in err_glos:
            print(f"[ERROR] {e}")
        return 1
    destino = rutas.glosario_d / f"{id_}.json"
    if id_ in glosario or destino.exists():
        print(f"[ERROR] El efecto '{id_}' ya existe en el glosario efectivo.")
        return 1
    plantilla_efecto = {k: (id_ if k == "id" else (None if k == "recetario" else "")) for k in CAMPOS_EFECTO}
    _escribir_json(destino, plantilla_efecto)
    print(f"[OK] Efecto creado: {destino}")
    return 0


def _recolectar_entradas(rutas: Rutas) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    fichas_ent: list[dict[str, Any]] = []
    if rutas.fichas.is_dir():
        for arch in sorted(p for p in rutas.fichas.glob("*.json") if not p.name.startswith("_")):
            d = _leer_json(arch)
            fichas_ent.append(
                {
                    "id": d.get("id", arch.stem),
                    "nombre": d.get("nombre", ""),
                    "sector": d.get("sector", ""),
                    "tono": d.get("tono", ""),
                    "nivel": d.get("nivel", ""),
                    "efectos": d.get("efectos", []),
                    "momento_firma": d.get("momento_firma", ""),
                    "nota_usuario": d.get("nota_usuario"),
                    "ruta": f"fichas/{arch.name}",
                    "origen": "ficha",
                }
            )

    refs_ent: list[dict[str, Any]] = []
    if rutas.referencias.is_file():
        antiguas = _leer_json(rutas.referencias)
        if isinstance(antiguas, list):
            for r in antiguas:
                rid = r.get("id", "")
                vecinos = r.get("sectores_vecinos") or []
                sector_txt = r.get("sector", "")
                if vecinos:
                    sector_txt = f"{sector_txt} ({', '.join(vecinos)})" if sector_txt else ", ".join(vecinos)
                refs_ent.append(
                    {
                        "id": rid,
                        "nombre": r.get("nombre", ""),
                        "sector": sector_txt,
                        "tono": r.get("tono", ""),
                        "nivel": r.get("nivel", ""),
                        "efectos": r.get("tecnicas", []) or [],
                        "momento_firma": r.get("momento_firma", ""),
                        "nota_usuario": None,
                        "ruta": f"referencias/indice.json#{rid}",
                        "origen": "referencias_antiguas",
                    }
                )
    return fichas_ent, refs_ent


def cmd_indice(rutas: Rutas) -> int:
    fichas_ent, refs_ent = _recolectar_entradas(rutas)
    todas = fichas_ent + refs_ent
    salida = {
        "_aviso": "ARCHIVO GENERADO AUTOMATICAMENTE por biblioteca_refs.py indice - NO EDITAR A MANO.",
        "generado_en": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(todas),
        "total_fichas": len(fichas_ent),
        "total_referencias_antiguas": len(refs_ent),
        "entradas": todas,
    }
    destino = rutas.fichas / "_indice.json"
    _escribir_json(destino, salida)
    print(f"[OK] Indice regenerado: {destino} ({len(fichas_ent)} fichas + {len(refs_ent)} antiguas = {len(todas)}).")
    return 0


def buscar_referencias(
    rutas: Rutas,
    sector: str | None = None,
    tono: str | None = None,
    efectos: list[str] | None = None,
    top: int = 5,
) -> list[tuple[int, dict[str, Any], list[str]]]:
    fichas_ent, refs_ent = _recolectar_entradas(rutas)
    entradas = fichas_ent + refs_ent
    q_sector = _norm(sector or "")
    q_tono = _norm(tono or "")
    q_efectos: list[str] = []
    for ef in efectos or []:
        for parte in ef.split(","):
            p = _norm(parte)
            if p:
                q_efectos.append(p)
    hay_filtro = bool(q_sector or q_tono or q_efectos)

    resultados: list[tuple[int, dict[str, Any], list[str]]] = []
    for ent in entradas:
        pts = 0
        motivos: list[str] = []
        s_txt = _norm(ent.get("sector", ""))
        t_txt = _norm(ent.get("tono", ""))
        ef_list = [_norm(x) for x in (ent.get("efectos") or [])]

        if q_sector:
            if q_sector in s_txt:
                pts += 3
                motivos.append(f"sector:{sector}")
            else:
                pals = [p for p in re.split(r"\W+", q_sector) if len(p) >= 3]
                if any(p in s_txt for p in pals):
                    pts += 2
                    motivos.append(f"sector~:{sector}")

        if q_tono:
            if q_tono in t_txt:
                pts += 2
                motivos.append(f"tono:{tono}")
            else:
                pals = [p for p in re.split(r"\W+", q_tono) if len(p) >= 3]
                if any(p in t_txt for p in pals):
                    pts += 1
                    motivos.append(f"tono~:{tono}")

        for qef in q_efectos:
            if qef in ef_list:
                pts += 3
                motivos.append(f"efecto:{qef}")
            elif any(qef in e for e in ef_list):
                pts += 1
                motivos.append(f"efecto~:{qef}")

        if not hay_filtro or pts > 0:
            resultados.append((pts, ent, motivos))

    resultados.sort(
        key=lambda x: (
            -x[0],
            0 if x[1].get("origen") == "ficha" else 1,
            -(x[1].get("nota_usuario") or 0),
            x[1].get("id", ""),
        )
    )
    return resultados[: max(1, top)]


def cmd_buscar(sector: str | None, tono: str | None, efectos: list[str] | None, top: int, rutas: Rutas) -> int:
    res = buscar_referencias(rutas, sector=sector, tono=tono, efectos=efectos, top=top)
    if not res:
        print("Sin coincidencias.")
        return 0
    for idx, (pts, ent, motivos) in enumerate(res, 1):
        m = ", ".join(motivos) if motivos else "sin filtro"
        print(f"{idx}. [{pts} pts] {ent['id']} ({ent['origen']}) - {ent['nombre']}")
        print(f"   sector: {ent['sector']} | tono: {ent['tono'] or '-'} | ruta: {ent['ruta']} | match: {m}")
    return 0


def cmd_nota(id_: str, valor_str: str, comentario: str, rutas: Rutas) -> int:
    try:
        val_f = float(valor_str.replace(",", "."))
    except ValueError:
        print(f"[ERROR] Nota invalida '{valor_str}': debe ser un numero entre 1 y 10.")
        return 1
    if not (1.0 <= val_f <= 10.0):
        print(f"[ERROR] Nota fuera de rango ({val_f}): debe estar entre 1 y 10.")
        return 1
    nota_num: int | float = int(val_f) if val_f.is_integer() else val_f

    ruta_ficha = rutas.fichas / f"{id_}.json"
    if not ruta_ficha.is_file():
        print(f"[ERROR] No existe la ficha: {ruta_ficha}")
        return 1

    datos = _leer_json(ruta_ficha)
    datos["nota_usuario"] = nota_num
    datos["comentario_usuario"] = comentario
    _escribir_json(ruta_ficha, datos)

    registro = {
        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "id": id_,
        "nota_usuario": nota_num,
        "comentario_usuario": comentario,
    }
    ruta_log = rutas.fichas / "notas.jsonl"
    with ruta_log.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(registro, ensure_ascii=False) + "\n")

    print(f"[OK] Nota guardada en {ruta_ficha.name} ({nota_num}/10) y registrada en {ruta_log.name}.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="biblioteca_refs.py", description="Gestion aditiva de fichas de referencia.")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_nueva = sub.add_parser("nueva", help="Crea fichas/<id>.json desde _plantilla.json")
    p_nueva.add_argument("id")

    p_val = sub.add_parser("validar", help="Valida una ficha o todas")
    p_val.add_argument("id", nargs="?")
    p_val.add_argument("--todas", action="store_true")

    p_ef = sub.add_parser("efecto-nuevo", help="Crea glosario_efectos.d/<id>.json vacio")
    p_ef.add_argument("id")

    sub.add_parser("indice", help="Regenera fichas/_indice.json")

    p_bus = sub.add_parser("buscar", help="Busca referencias parecidas")
    p_bus.add_argument("--sector", default=None)
    p_bus.add_argument("--tono", default=None)
    p_bus.add_argument("--efecto", action="append", default=[])
    p_bus.add_argument("--top", type=int, default=5)

    p_nota = sub.add_parser("nota", help="Guarda nota_usuario y comentario_usuario en ficha + notas.jsonl")
    p_nota.add_argument("id")
    p_nota.add_argument("valor")
    p_nota.add_argument("comentario")
    return p


def main(argv: list[str] | None = None, rutas: Rutas | None = None) -> int:
    rutas = rutas or Rutas.por_defecto()
    args = build_parser().parse_args(argv)
    if args.cmd == "nueva":
        return cmd_nueva(args.id, rutas)
    if args.cmd == "validar":
        return cmd_validar(args.id, args.todas, rutas)
    if args.cmd == "efecto-nuevo":
        return cmd_efecto_nuevo(args.id, rutas)
    if args.cmd == "indice":
        return cmd_indice(rutas)
    if args.cmd == "buscar":
        return cmd_buscar(args.sector, args.tono, args.efecto, args.top, rutas)
    if args.cmd == "nota":
        return cmd_nota(args.id, args.valor, args.comentario, rutas)
    return 1


if __name__ == "__main__":
    sys.exit(main())
