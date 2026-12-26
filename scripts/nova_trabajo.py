"""nova_trabajo: el trabajo vivo de Nova (scratch, documentos, proyectos...) en la carpeta que elija el usuario.

De fabrica todo esta en ~/.gemini/antigravity y no hay que hacer nada. Quien lo quiera en otro disco o en la carpeta de
una nube (Drive, OneDrive, iCloud, Dropbox...) elige una; Nova nunca busca ni usa ninguna por su cuenta.

Subcomandos:
  - elegir <carpeta>: desde ahora el trabajo va alli (solo en este equipo). `elegir --quitar` vuelve a lo normal; no mueve nada.
  - estado: que carpeta hay elegida y que queda por llevar.
  - migra [--simula] [--a-fondo]: lleva lo local a esa carpeta sin pisar nada (scratch/documentos/proyectos; memoria viva,
    temporal y banco_medios solo COPIAN lo que falta, sin mover los locales).
    Mismo tamano y misma fecha = igual sin leerlo (se cuenta como 'sin_leer'); --a-fondo lee y compara todo.
    Lo que una migracion real va a mover del local a la copia se lee siempre.
  - builds <carpeta> [--comando ...] [--salida dist]: compila proyectos JS fuera de la nube (sin node_modules en ella).
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_comun  # noqa: E402
import nova_rutas  # noqa: E402

# (carpeta local bajo antigravity, destino en la carpeta elegida)
PAREJAS: tuple[tuple[str, str], ...] = (
    ("scratch", "scratch"),
    ("documentos_generados", "documentos"),
    ("proyectos", "proyectos"),
)

# Memoria viva, temporal y banco_medios. Se COPIAN solo si alli no existen;
# los locales NO se mueven ni se borran (siguen de plan B si la carpeta no se ve). (nombre, carpeta local bajo antigravity,
# destino en la carpeta elegida, solo estos nombres de primer nivel o None = todo)
PAREJAS_COPIA: tuple[tuple[str, str, str, tuple[str, ...] | None], ...] = (
    ("memoria_viva", "memory", "memoria", ("ultimo_contexto_puente.md", "chat_logs", "emergency_checkpoints")),
    ("temporal", "temporal", "temporal", None),
    ("banco_medios", "herramientas/diseno/datos/banco_medios", "banco_medios", None),
)

DIRS_IGNORADOS = frozenset({
    "__pycache__",
    "node_modules",
    ".next",
    ".venv",
    "venv",
    "dist",
    ".cache",
})

DIRS_EXCLUIDOS_BUILD = frozenset({
    "node_modules",
    ".next",
    "dist",
    ".cache",
    "__pycache__",
    ".venv",
    "venv",
})

MARCADOR_SALA_ESPERA = "esto es solo la sala de espera de Antigravity"
TEXTO_LEEME = (
    "El trabajo de Nova vive ahora en la carpeta que elegiste;\n"
    "esto es solo la sala de espera de Antigravity.\n"
    "Consulta el estado con: nova_trabajo.py estado\n"
)


@dataclass
class Contadores:
    copiados: int = 0
    iguales: int = 0
    sin_leer: int = 0  # de los iguales, los dados por buenos por tamano y fecha
    conflictos: int = 0
    ignorados: int = 0
    errores: int = 0
    detalle_conflictos: list[str] = field(default_factory=list)
    detalle_errores: list[str] = field(default_factory=list)

    def sumar(self, otro: Contadores) -> None:
        self.copiados += otro.copiados
        self.iguales += otro.iguales
        self.sin_leer += otro.sin_leer
        self.conflictos += otro.conflictos
        self.ignorados += otro.ignorados
        self.errores += otro.errores
        self.detalle_conflictos.extend(otro.detalle_conflictos)
        self.detalle_errores.extend(otro.detalle_errores)


def _es_archivo_ignorado(nombre: str) -> bool:
    return nombre.lower().endswith(".pyc")


def _sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(65536), b""):
            h.update(bloque)
    return h.hexdigest()


def _mismo_contenido(a: Path, b: Path) -> bool:
    try:
        if a.stat().st_size != b.stat().st_size:
            return False
        return _sha256(a) == _sha256(b)
    except OSError:
        return False


MARGEN_FECHA_NS = 2_000_000  # hay nubes que guardan la fecha en milisegundos


def _ficha(ruta: Path, listados: dict[str, dict[str, tuple[int, int]]]) -> tuple[int, int] | None:
    """(tamano, fecha) sacada del listado de su carpeta: en una nube, un listado cuesta como preguntar por un archivo."""
    carpeta = str(ruta.parent)
    if carpeta not in listados:
        fichas: dict[str, tuple[int, int]] = {}
        try:
            with os.scandir(carpeta) as entradas:
                for e in entradas:
                    if e.is_file(follow_symlinks=False):
                        st = e.stat(follow_symlinks=False)
                        fichas[e.name] = (st.st_size, st.st_mtime_ns)
        except OSError:
            fichas = {}
        listados[carpeta] = fichas
    return listados[carpeta].get(ruta.name)


def _misma_ficha(a: Path, b: Path, listados: dict[str, dict[str, tuple[int, int]]]) -> bool:
    """Mismo tamano y misma fecha: se da por igual sin leerlo (quien llama lo cuenta en 'sin_leer')."""
    fa, fb = _ficha(a, listados), _ficha(b, listados)
    return fa is not None and fb is not None and fa[0] == fb[0] and abs(fa[1] - fb[1]) < MARGEN_FECHA_NS


def _es_sala_espera(carpeta: Path) -> bool:
    if not carpeta.is_dir():
        return False
    try:
        # Las carpetas vacias (p. ej. seguridad\ creada por una herramienta) no cuentan como trabajo pendiente.
        entradas = [e for e in carpeta.iterdir() if not (e.is_dir() and not any(p.is_file() for p in e.rglob("*")))]
    except OSError:
        return False
    if len(entradas) != 1 or entradas[0].name != "LEEME.md" or not entradas[0].is_file():
        return False
    try:
        return MARCADOR_SALA_ESPERA in entradas[0].read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


def _contar_archivos_utiles(carpeta: Path) -> int:
    if not carpeta.is_dir() or _es_sala_espera(carpeta):
        return 0
    total = 0
    for _, dirs, files in os.walk(carpeta):
        dirs[:] = [d for d in dirs if d not in DIRS_IGNORADOS]
        for f in files:
            if not _es_archivo_ignorado(f):
                total += 1
    return total


def _nombre_conflicto(destino: Path, etiqueta: str, mtime: float, indice: int = 1) -> Path:
    fecha = datetime.fromtimestamp(mtime).strftime("%Y%m%d")
    sufijo_idx = "" if indice == 1 else f"-{indice}"
    return destino.with_name(f"{destino.stem}.de_{etiqueta}-{fecha}{sufijo_idx}{destino.suffix}")


def _resolver_hueco_conflicto(
    destino: Path,
    etiqueta: str,
    archivo_ref: Path,
    simulados: dict[Path, Path],
) -> tuple[Path, bool]:
    """Busca un nombre libre al lado o detecta si ya existe una copia identica."""
    mtime = archivo_ref.stat().st_mtime
    indice = 1
    while True:
        candidato = _nombre_conflicto(destino, etiqueta, mtime, indice)
        existente = simulados.get(candidato) or (candidato if candidato.is_file() else None)
        if existente is None:
            return candidato, False
        if _mismo_contenido(existente, archivo_ref):
            return candidato, True
        indice += 1


def _copiar_fuente(
    fuente: Path,
    destino_dir: Path,
    etiqueta: str,
    simula: bool,
    simulados: dict[Path, Path],
    etiquetas_destino: dict[Path, str],
    listados: dict | None = None,  # None = leer siempre
) -> Contadores:
    stats = Contadores()
    if not fuente.is_dir() or _es_sala_espera(fuente):
        return stats

    for raiz_actual, dirs, files in os.walk(fuente):
        ignorados_aqui = [d for d in dirs if d in DIRS_IGNORADOS]
        stats.ignorados += len(ignorados_aqui)
        dirs[:] = [d for d in dirs if d not in DIRS_IGNORADOS]
        rel_dir = Path(raiz_actual).relative_to(fuente)

        for nombre in files:
            if _es_archivo_ignorado(nombre):
                stats.ignorados += 1
                continue
            origen = Path(raiz_actual) / nombre
            destino = destino_dir / rel_dir / nombre
            try:
                _procesar_archivo(
                    origen, destino, etiqueta, simula, simulados, etiquetas_destino, stats, listados
                )
            except OSError as exc:
                stats.errores += 1
                stats.detalle_errores.append(f"{origen}: {exc}")
    return stats


def _procesar_archivo(
    origen: Path,
    destino: Path,
    etiqueta: str,
    simula: bool,
    simulados: dict[Path, Path],
    etiquetas_destino: dict[Path, str],
    stats: Contadores,
    listados: dict | None = None,  # None = leer siempre
) -> None:
    # lo escrito en esta pasada esta en simulados: el listado de la carpeta solo vale para lo que no se ha tocado
    if listados is not None and _misma_ficha(simulados.get(destino) or destino, origen, listados):
        stats.iguales += 1
        stats.sin_leer += 1
        return

    existente = simulados.get(destino) or (destino if destino.is_file() else None)
    if existente is None:
        if not simula:
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(origen, destino)
        simulados[destino] = origen
        etiquetas_destino[destino] = etiqueta
        stats.copiados += 1
        return

    if _mismo_contenido(existente, origen):
        stats.iguales += 1
        return

    mtime_orig = origen.stat().st_mtime
    mtime_dest = existente.stat().st_mtime

    if mtime_orig > mtime_dest:
        etiqueta_vieja = etiquetas_destino.get(destino, "previo")
        copia_lado, ya_estaba = _resolver_hueco_conflicto(destino, etiqueta_vieja, existente, simulados)
        if not simula:
            destino.parent.mkdir(parents=True, exist_ok=True)
            if not ya_estaba:
                shutil.copy2(existente, copia_lado)
            shutil.copy2(origen, destino)
        simulados[copia_lado] = existente
        simulados[destino] = origen
        etiquetas_destino[destino] = etiqueta
        stats.conflictos += 1
        stats.detalle_conflictos.append(f"{destino.name} (gana {etiqueta}, copia en {copia_lado.name})")
        return

    copia_lado, ya_estaba = _resolver_hueco_conflicto(destino, etiqueta, origen, simulados)
    if ya_estaba:
        stats.iguales += 1
        return
    if not simula:
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(origen, copia_lado)
    simulados[copia_lado] = origen
    stats.conflictos += 1
    stats.detalle_conflictos.append(f"{destino.name} (se conserva destino, copia en {copia_lado.name})")


def _archivos_pareja_copia(fuente: Path, filtro: tuple[str, ...] | None) -> list[tuple[Path, Path]]:
    """(origen, ruta relativa) de los archivos utiles de `fuente`, limitados a `filtro` (nombres de primer nivel)."""
    if not fuente.is_dir() or _es_sala_espera(fuente):
        return []
    salida: list[tuple[Path, Path]] = []
    for raiz_actual, dirs, files in os.walk(fuente):
        rel_dir = Path(raiz_actual).relative_to(fuente)
        dirs[:] = [d for d in dirs if d not in DIRS_IGNORADOS and (filtro is None or rel_dir != Path(".") or d in filtro)]
        for nombre in files:
            if _es_archivo_ignorado(nombre):
                continue
            if filtro is not None and rel_dir == Path(".") and nombre not in filtro:
                continue
            salida.append((Path(raiz_actual) / nombre, rel_dir / nombre))
    return salida


def _faltantes_pareja_copia(fuente: Path, destino: Path, filtro: tuple[str, ...] | None) -> int:
    """Archivos de `fuente` que no existen en `destino` (lo que migra copiaria)."""
    return sum(1 for _, rel in _archivos_pareja_copia(fuente, filtro) if not (destino / rel).is_file())


def _copiar_faltantes(fuente: Path, destino: Path, filtro: tuple[str, ...] | None, simula: bool,
                      simulados: set[Path], listados: dict | None = None) -> Contadores:
    """Copia a `destino` solo lo que alli no existe. Si existe: igual -> iguales; distinto -> conflicto (no se toca)."""
    stats = Contadores()
    for origen, rel in _archivos_pareja_copia(fuente, filtro):
        dest = destino / rel
        try:
            if listados is not None and dest not in simulados and _misma_ficha(origen, dest, listados):
                stats.iguales += 1
                stats.sin_leer += 1
                continue
            if dest in simulados or dest.is_file():
                if dest in simulados or _mismo_contenido(origen, dest):
                    stats.iguales += 1
                else:
                    stats.conflictos += 1
                    stats.detalle_conflictos.append(f"{rel} (ya estaba en destino distinto; se conserva el destino)")
                continue
            if not simula:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(origen, dest)
            simulados.add(dest)
            stats.copiados += 1
        except OSError as exc:
            stats.errores += 1
            stats.detalle_errores.append(f"{origen}: {exc}")
    return stats


def _mover_local_a_respaldo(carpeta_local: Path, nombre_local: str, eq: str) -> Path:
    hoy = datetime.now().strftime("%Y-%m-%d")
    respaldo_dir = nova_rutas._local_antigravity_dir() / "backups" / f"trabajo_{hoy}"
    respaldo_dir.mkdir(parents=True, exist_ok=True)
    destino = respaldo_dir / f"{nombre_local}_local_{eq}"
    if destino.exists():
        marca = datetime.now().strftime("%H%M%S")
        destino = respaldo_dir / f"{nombre_local}_local_{eq}_{marca}"
    shutil.move(str(carpeta_local), str(destino))
    carpeta_local.mkdir(parents=True, exist_ok=True)
    (carpeta_local / "LEEME.md").write_text(TEXTO_LEEME, encoding="utf-8")
    return destino


def _escribir_informe(
    trabajo_raiz: Path,
    eq: str,
    por_pareja: list[tuple[str, Contadores]],
    respaldos: list[tuple[str, Path]],
) -> Path:
    carpeta = trabajo_raiz / "_migracion"
    carpeta.mkdir(parents=True, exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d-%H%M")
    ruta = carpeta / f"migracion_{marca}_{eq}.md"
    lineas = [
        f"# Trabajo llevado a la carpeta elegida ({eq} - {marca})",
        "",
        f"Destino: `{trabajo_raiz}`",
        "",
        "## Resumen por carpeta",
    ]
    for nombre, st in por_pareja:
        lineas.append(
            f"- {nombre}: copiados={st.copiados}, iguales={st.iguales}, "
            f"conflictos={st.conflictos}, ignorados={st.ignorados}, errores={st.errores}"
        )
    if respaldos:
        lineas.extend(["", "## Respaldos locales"])
        for nombre, ruta_resp in respaldos:
            lineas.append(f"- {nombre} -> `{ruta_resp}`")
    conflictos = [c for _, st in por_pareja for c in st.detalle_conflictos]
    if conflictos:
        lineas.extend(["", "## Conflictos resueltos sin pisar"])
        lineas.extend(f"- {c}" for c in conflictos)
    errores = [e for _, st in por_pareja for e in st.detalle_errores]
    if errores:
        lineas.extend(["", "## Errores"])
        lineas.extend(f"- {e}" for e in errores)
    ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return ruta


EXT_REGISTROS = (".log", ".jsonl", ".txt", ".json")
EXT_REGISTROS_ORQUESTADOR = EXT_REGISTROS + (".md",)  # los informes del orquestador son .md


def _registros_pendientes(local_base: Path, destino: Path) -> list[tuple[Path, Path]]:
    """Archivos de memory/registros (y orquestador/) locales que aun no estan en `destino` (registros_dir)."""
    origen = local_base / "memory" / "registros"
    if not origen.is_dir():
        return []
    try:
        if origen.resolve() == destino.resolve():
            return []
    except OSError:
        pass
    mezclados = _leer_sello(destino)
    pares: list[tuple[Path, Path]] = []
    for carpeta, exts in ((origen, EXT_REGISTROS), (origen / "orquestador", EXT_REGISTROS_ORQUESTADOR)):
        if not carpeta.is_dir():
            continue
        for f in sorted(carpeta.iterdir()):
            if f.is_file() and f.suffix.lower() in exts:
                dest = destino / f.relative_to(origen)
                if not dest.exists():
                    pares.append((f, dest))
                elif f.suffix.lower() in EXT_MEZCLA and str(f.relative_to(origen)) not in mezclados:
                    pares.append((f, dest))  # el hook ya creo el archivo nuevo: se mezcla el historico delante (una vez)
    return pares


EXT_MEZCLA = (".log", ".jsonl")
SELLO_MEZCLA = ".registros_mezclados.txt"


def _leer_sello(destino: Path) -> set[str]:
    try:
        return {l.strip() for l in (destino / SELLO_MEZCLA).read_text(encoding="utf-8").splitlines() if l.strip()}
    except OSError:
        return set()


def _migrar_registros(local_base: Path, simula: bool) -> tuple[int, int]:
    """Copia (sin borrar los locales) los registros que faltan en registros_dir. Devuelve (copiados, errores)."""
    destino = nova_rutas.registros_dir(crear=False)
    copiados = errores = 0
    for origen, dest in _registros_pendientes(local_base, destino):
        if simula:
            copiados += 1
            continue
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                # historico local delante de lo nuevo
                dest.write_bytes(origen.read_bytes() + dest.read_bytes())
            else:
                shutil.copy2(origen, dest)
            # sello: este historico ya esta alli (copiado o mezclado); no se vuelve a mezclar
            with open(destino / SELLO_MEZCLA, "a", encoding="utf-8") as fs:
                fs.write(str(origen.relative_to(local_base / "memory" / "registros")) + "\n")
            copiados += 1
        except OSError as exc:
            errores += 1
            print(f"  error copiando registro {origen.name}: {exc}", file=sys.stderr)
    return copiados, errores


def cmd_elegir(carpeta: str | None, quitar: bool = False) -> int:
    archivo = nova_rutas.archivo_eleccion()
    if os.environ.get("NOVA_TRABAJO", "").strip():
        print("Aviso: la variable NOVA_TRABAJO esta puesta y manda sobre lo que elijas aqui.", file=sys.stderr)
    if quitar:
        antes = nova_rutas.trabajo_elegido()
        archivo.unlink(missing_ok=True)
        print(f"Nova vuelve a trabajar en {nova_rutas._local_antigravity_dir()}."
              + (f" Lo que hay en {antes} sigue alli: no se mueve nada." if antes else ""))
        return 0
    ruta = Path(carpeta or "").expanduser()
    if not carpeta or not ruta.is_absolute():
        print("Error: di la ruta completa de la carpeta.", file=sys.stderr)
        return 2
    ruta = ruta.resolve()
    casa = nova_rutas._local_antigravity_dir().parent.resolve()
    if ruta == casa or casa in ruta.parents or ruta in casa.parents:
        print(f"Error: elige una carpeta aparte, que no este dentro de {casa} ni lo contenga.", file=sys.stderr)
        return 2
    try:
        ruta.mkdir(parents=True, exist_ok=True)
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text(str(ruta) + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"Error: no se puede usar {ruta}: {exc}", file=sys.stderr)
        return 1
    print(f"Desde ahora el trabajo va a {ruta}\nPara llevar lo que ya tienes: nova_trabajo.py migra --simula (solo cuenta) y luego "
          "migra.\nCierra y abre Antigravity para que todas las piezas la usen.")
    return 0


def cmd_estado() -> int:
    raiz_trabajo = nova_rutas.trabajo_raiz()
    elegida = nova_rutas.trabajo_elegido()
    local_base = nova_rutas._local_antigravity_dir()

    print(f"Equipo: {nova_rutas.equipo()}")
    print(f"Trabajo vivo: {raiz_trabajo or local_base}{'' if raiz_trabajo else ' (lo normal, sin carpeta aparte)' if not elegida else ''}")
    if elegida and raiz_trabajo is None:
        print(f"Estado: NO SE VE la carpeta elegida ({elegida}): conecta el disco o abre la nube; mientras, todo va en local (codigo 2)")
        return 2
    if raiz_trabajo is None:
        print("Estado: TODO EN SU SITIO (codigo 0)")
        return 0

    pendientes_total = 0
    for nombre_local, nombre_dest in PAREJAS:
        carpeta_local = local_base / nombre_local
        pendientes = _contar_archivos_utiles(carpeta_local)
        pendientes_total += pendientes
        marca = "sala de espera" if _es_sala_espera(carpeta_local) else f"{pendientes} archivos"
        print(f"  local/{nombre_local} -> {nombre_dest}: {marca}")

    for nombre, local_rel, nombre_dest, filtro in PAREJAS_COPIA:
        origen = local_base / Path(local_rel)
        faltan = _faltantes_pareja_copia(origen, raiz_trabajo / nombre_dest, filtro)
        pendientes_total += faltan
        print(f"  local/{local_rel} -> {nombre_dest}: {faltan} archivos sin copiar")

    destino_reg = nova_rutas.registros_dir(crear=False)
    pend_reg = len(_registros_pendientes(local_base, destino_reg))
    print(f"  registros -> {destino_reg}: {pend_reg} archivos locales sin copiar (solo informativo)")

    if pendientes_total > 0:
        print(f"Estado: FALTA MIGRAR ({pendientes_total} archivos pendientes en local, codigo 1)")
        return 1
    print("Estado: TODO EN SU SITIO (codigo 0)")
    return 0


def cmd_migra(simula: bool = False, a_fondo: bool = False) -> int:
    raiz_trabajo = nova_rutas.trabajo_raiz()
    if raiz_trabajo is None:
        print("Error: no hay carpeta de trabajo elegida, o no se ve ahora (nova_trabajo.py elegir <carpeta>).", file=sys.stderr)
        return 2

    local_base = nova_rutas._local_antigravity_dir()
    eq = nova_rutas.equipo()

    listados: dict | None = None if a_fondo else {}
    simulados: dict[Path, Path] = {}
    etiquetas_destino: dict[Path, str] = {}
    total = Contadores()
    por_pareja: list[tuple[str, Contadores]] = []
    locales_a_mover: list[tuple[Path, str]] = []

    modo = "SIMULACION (sin escribir)" if simula else "REAL"
    print(f"Migracion {modo} -> {raiz_trabajo} (equipo: {eq})")

    for nombre_local, nombre_dest in PAREJAS:
        dest_dir = raiz_trabajo / nombre_dest
        st_pareja = Contadores()

        fuente_local = local_base / nombre_local
        if fuente_local.is_dir() and not _es_sala_espera(fuente_local):
            st_loc = _copiar_fuente(
                fuente_local, dest_dir, eq, simula, simulados, etiquetas_destino,
                listados if simula else None,  # esta carpeta se mueve al respaldo: se lee siempre
            )
            st_pareja.sumar(st_loc)
            locales_a_mover.append((fuente_local, nombre_local))

        por_pareja.append((nombre_dest, st_pareja))
        total.sumar(st_pareja)
        print(
            f"  {nombre_dest}: copiados={st_pareja.copiados}, iguales={st_pareja.iguales}, "
            f"conflictos={st_pareja.conflictos}, ignorados={st_pareja.ignorados}, errores={st_pareja.errores}"
        )

    simulados_copia: set[Path] = set()
    for nombre, local_rel, nombre_dest, filtro in PAREJAS_COPIA:
        dest_dir = raiz_trabajo / nombre_dest
        st_pareja = Contadores()
        st_pareja.sumar(_copiar_faltantes(local_base / Path(local_rel), dest_dir, filtro, simula, simulados_copia,
                                           listados))
        por_pareja.append((nombre_dest, st_pareja))
        total.sumar(st_pareja)
        print(
            f"  {nombre_dest}: copiados={st_pareja.copiados}, iguales={st_pareja.iguales}, "
            f"conflictos={st_pareja.conflictos}, ignorados={st_pareja.ignorados}, errores={st_pareja.errores}"
        )

    reg_copiados, reg_errores = _migrar_registros(local_base, simula)
    total.errores += reg_errores
    print(f"  registros -> {nova_rutas.registros_dir(crear=False)}: copiados={reg_copiados}, errores={reg_errores}")

    print(
        f"TOTAL: copiados={total.copiados}, iguales={total.iguales}, "
        f"conflictos={total.conflictos}, ignorados={total.ignorados}, errores={total.errores}"
    )
    if total.sin_leer:
        print(f"OJO: {total.sin_leer} de los iguales lo son por tamano y fecha, SIN LEERLOS (--a-fondo los compara enteros)")

    respaldos: list[tuple[str, Path]] = []
    if not simula:
        if total.errores == 0:
            for carpeta_local, nombre_local in locales_a_mover:
                ruta_resp = _mover_local_a_respaldo(carpeta_local, nombre_local, eq)
                respaldos.append((nombre_local, ruta_resp))
        informe = _escribir_informe(raiz_trabajo, eq, por_pareja, respaldos)
        print(f"Informe: {informe}")

    return 0 if total.errores == 0 else 1


def _copiar_fuentes_build(origen: Path, destino: Path, salida: str) -> int:
    excluidos = set(DIRS_EXCLUIDOS_BUILD)
    if salida:
        excluidos.add(salida)
    copiados = 0
    destino.mkdir(parents=True, exist_ok=True)
    for raiz_actual, dirs, files in os.walk(origen):
        dirs[:] = [d for d in dirs if d not in excluidos]
        rel = Path(raiz_actual).relative_to(origen)
        (destino / rel).mkdir(parents=True, exist_ok=True)
        for f in files:
            if _es_archivo_ignorado(f):
                continue
            src = Path(raiz_actual) / f
            dst = destino / rel / f
            if not dst.is_file() or not _mismo_contenido(src, dst):
                shutil.copy2(src, dst)
                copiados += 1
    return copiados


def _ejecutor_shell(cmd: str, cwd: Path) -> int:
    proc = subprocess.run(cmd, cwd=str(cwd), shell=True)
    return proc.returncode


def ejecutar_builds(
    carpeta_proyecto: Path,
    comando: str = "npm run build",
    salida: str = "dist",
    ejecutor: Callable[[str, Path], int] = _ejecutor_shell,
) -> int:
    origen = carpeta_proyecto.resolve()
    if not origen.is_dir():
        print(f"Error: no existe la carpeta del proyecto: {origen}", file=sys.stderr)
        return 2
    # la carpeta de salida se sustituye entera: solo un nombre suelto que no sea codigo del proyecto
    if Path(salida).name != salida or salida.lower() in ("", ".", "..", ".git", "src", "app", "public", "node_modules"):
        print(f"Error: '{salida}' no vale como carpeta de salida", file=sys.stderr)
        return 2

    destino = nova_rutas.builds_dir(origen.name, crear=True)
    copiados = _copiar_fuentes_build(origen, destino, salida)
    print(f"Fuentes sincronizadas en {destino} ({copiados} archivos actualizados)")

    cmd_limpio = (comando or "").strip()
    if not cmd_limpio:
        print("Comando vacio: solo copia de fuentes completada.")
        return 0

    if not (destino / "package.json").is_file():
        print(f"Error: falta package.json en {origen}", file=sys.stderr)
        return 2

    cmd_install = "npm ci" if (destino / "package-lock.json").is_file() else "npm install"
    rc = ejecutor(cmd_install, destino)
    if rc != 0:
        print(f"Error ejecutando '{cmd_install}' (codigo {rc})", file=sys.stderr)
        return rc

    rc = ejecutor(cmd_limpio, destino)
    if rc != 0:
        print(f"Error ejecutando '{cmd_limpio}' (codigo {rc})", file=sys.stderr)
        return rc

    salida_build = destino / salida
    if not salida_build.is_dir():
        print(f"Error: no se genero la carpeta de salida '{salida}' en {destino}", file=sys.stderr)
        return 1

    salida_destino = origen / salida
    if salida_destino.exists():
        shutil.rmtree(salida_destino)
    shutil.copytree(salida_build, salida_destino)
    print(f"Salida copiada de vuelta a {salida_destino}")
    return 0


def _construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Donde guarda Nova tu trabajo.")
    sub = parser.add_subparsers(dest="subcomando", required=True)
    p_elegir = sub.add_parser("elegir", help="Elige otra carpeta para el trabajo de Nova.")
    p_elegir.add_argument("carpeta", nargs="?", help="Ruta completa.")
    p_elegir.add_argument("--quitar", action="store_true", help="Volver a la carpeta de siempre (no mueve nada).")
    sub.add_parser("estado", help="Que carpeta hay elegida y que queda por llevar.")
    p_migra = sub.add_parser("migra", help="Lleva el trabajo local a la carpeta elegida.")
    p_migra.add_argument("--simula", action="store_true", help="Solo cuenta sin escribir nada.")
    p_migra.add_argument("--a-fondo", action="store_true",
                         help="Lee y compara (sha256) tambien los de mismo tamano y fecha.")
    p_builds = sub.add_parser("builds", help="Compila un proyecto en local, sin node_modules en la nube.")
    p_builds.add_argument("carpeta_proyecto", help="Carpeta del proyecto.")
    p_builds.add_argument("--comando", default="npm run build", help="Comando de compilacion (vacio = solo copiar).")
    p_builds.add_argument("--salida", default="dist", help="Carpeta de salida a copiar de vuelta.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _construir_parser().parse_args(argv)
    if args.subcomando == "elegir":
        return cmd_elegir(args.carpeta, args.quitar)
    if args.subcomando == "estado":
        return cmd_estado()
    if args.subcomando == "migra":
        return cmd_migra(simula=args.simula, a_fondo=args.a_fondo)
    if args.subcomando == "builds":
        return ejecutar_builds(Path(args.carpeta_proyecto), comando=args.comando, salida=args.salida)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
