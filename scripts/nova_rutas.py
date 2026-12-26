"""nova_rutas: resolucion dinamica de rutas del trabajo vivo de Nova.

Solo biblioteca estandar (Python 3.10+). Todo cuelga de <NOVA_HOME>/antigravity.
Quien quiera su trabajo en otra carpeta (otro disco, una nube) la elige con
`nova_trabajo.py elegir <carpeta>` o con la variable NOVA_TRABAJO; no se detecta ni se usa ninguna nube sola.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
from pathlib import Path

import nova_comun

def archivo_eleccion() -> Path:
    """Donde se apunta la carpeta elegida. Es de ESTE equipo: nunca se sincroniza."""
    return nova_comun.datos_locales() / "carpeta_trabajo.txt"


def trabajo_elegido() -> Path | None:
    """La carpeta que eligio el usuario (NOVA_TRABAJO o `nova_trabajo.py elegir`), este o no conectada ahora."""
    texto = os.environ.get("NOVA_TRABAJO", "").strip()
    if not texto:
        try:
            texto = archivo_eleccion().read_text(encoding="utf-8").strip()
        except (OSError, UnicodeDecodeError):
            return None
    return Path(texto).expanduser() if texto else None


def trabajo_raiz() -> Path | None:
    """La carpeta elegida, o None (lo normal: todo en <NOVA_HOME>). Si se eligio con `elegir` y ahora no se ve
    (disco sin conectar), tambien None: se trabaja en local y `nova_trabajo.py migra` lo lleva despues."""
    ruta = trabajo_elegido()
    if ruta is None or os.environ.get("NOVA_TRABAJO", "").strip():
        return ruta
    return ruta if ruta.is_dir() else None


def trabajo_aparte() -> bool:
    """Indica si el trabajo esta en otra carpeta elegida por el usuario."""
    return trabajo_raiz() is not None


def _local_antigravity_dir() -> Path:
    base = os.environ.get("NOVA_HOME", "").strip()  # en cada llamada: los tests cambian el entorno
    return (Path(base) if base else Path.home() / ".gemini") / "antigravity"


def _resolver_subcarpeta(nombre_aparte: str, nombre_local: str, crear: bool = True) -> Path:
    raiz = trabajo_raiz()
    ruta = (raiz / nombre_aparte) if raiz is not None else (_local_antigravity_dir() / nombre_local)
    if crear:
        ruta.mkdir(parents=True, exist_ok=True)
    return ruta


def scratch_dir(crear: bool = True) -> Path:
    """Carpeta de scratch (en NOVA_TRABAJO o la local)."""
    return _resolver_subcarpeta("scratch", "scratch", crear=crear)


def documentos_dir(crear: bool = True) -> Path:
    """Carpeta de documentos generados (en NOVA_TRABAJO o la local)."""
    return _resolver_subcarpeta("documentos", "documentos_generados", crear=crear)


def proyectos_dir(crear: bool = True) -> Path:
    """Carpeta de fichas de proyectos (en NOVA_TRABAJO o la local)."""
    return _resolver_subcarpeta("proyectos", "proyectos", crear=crear)


def memoria_viva_dir(crear: bool = True) -> Path:
    """Memoria viva compartida (puente, chat_logs, emergency_checkpoints): en NOVA_TRABAJO o la memory local."""
    return _resolver_subcarpeta("memoria", "memory", crear=crear)


def temporal_dir(crear: bool = True) -> Path:
    """Adjuntos del chat e INDICE.md: en NOVA_TRABAJO o la carpeta temporal local de siempre."""
    return _resolver_subcarpeta("temporal", "temporal", crear=crear)


def banco_medios_dir(crear: bool = True) -> Path:
    """Banco de medios del cerebro de diseno: en NOVA_TRABAJO o la carpeta local de siempre."""
    return _resolver_subcarpeta("banco_medios", "herramientas/diseno/datos/banco_medios", crear=crear)


def builds_dir(nombre: str | None = None, crear: bool = False) -> Path:
    """Carpeta LOCAL de compilaciones: nunca se sincroniza."""
    ruta = nova_comun.datos_locales() / "builds"
    if nombre:
        ruta = ruta / nombre
    if crear:
        ruta.mkdir(parents=True, exist_ok=True)
    return ruta


def _registros_local() -> Path:
    """Carpeta local de siempre de los registros (lo normal, sin NOVA_TRABAJO)."""
    return _local_antigravity_dir() / "memory" / "registros"


def registros_dir(crear: bool = True) -> Path:
    """Registros de ESTE equipo: <trabajo>/registros/<equipo> (sin NOVA_TRABAJO, la local)."""
    raiz = trabajo_raiz()
    ruta = (raiz / "registros" / equipo()) if raiz is not None else _registros_local()
    if crear:
        try:
            ruta.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
    return ruta


def registros_todos(nombre: str) -> list[Path]:
    """El archivo `nombre` (admite subcarpeta) de TODOS los equipos que lo tengan, mas el local viejo."""
    encontrados: list[Path] = []
    vistos: set[str] = set()

    def _anadir(ruta: Path) -> None:
        try:
            if not ruta.is_file():
                return
            clave = os.path.normcase(str(ruta.resolve()))
        except OSError:
            return
        if clave not in vistos:
            vistos.add(clave)
            encontrados.append(ruta)

    raiz = trabajo_raiz()
    if raiz is not None:
        base = raiz / "registros"
        try:
            equipos = sorted(p for p in base.iterdir() if p.is_dir()) if base.is_dir() else []
        except OSError:
            equipos = []
        for carpeta in equipos:
            _anadir(carpeta / nombre)
    _anadir(_registros_local() / nombre)
    return encontrados


def registros_carpetas() -> list[Path]:
    """Carpetas de registros de TODOS los equipos (las que existan) mas la local vieja, sin duplicados."""
    carpetas: list[Path] = []
    vistos: set[str] = set()
    candidatas: list[Path] = []
    raiz = trabajo_raiz()
    if raiz is not None:
        try:
            base = raiz / "registros"
            if base.is_dir():
                candidatas += sorted(p for p in base.iterdir() if p.is_dir())
        except OSError:
            pass
    candidatas.append(_registros_local())
    for c in candidatas:
        try:
            if not c.is_dir():
                continue
            clave = os.path.normcase(str(c.resolve()))
        except OSError:
            continue
        if clave not in vistos:
            vistos.add(clave)
            carpetas.append(c)
    return carpetas


def equipo() -> str:
    """Nombre corto y estable del equipo en mayusculas."""
    env_eq = os.environ.get("NOVA_EQUIPO", "").strip()
    if env_eq:
        return env_eq
    nombre = os.environ.get("COMPUTERNAME") or socket.gethostname() or "EQUIPO"
    return nombre.strip().upper()


def resumen_rutas() -> dict[str, object]:
    """Devuelve un diccionario de solo lectura con todas las rutas resueltas."""
    raiz_trabajo = trabajo_raiz()
    return {
        "equipo": equipo(),
        "trabajo_aparte": trabajo_aparte(),
        "trabajo_raiz": str(raiz_trabajo) if raiz_trabajo else None,
        "scratch": str(scratch_dir(crear=False)),
        "documentos": str(documentos_dir(crear=False)),
        "proyectos": str(proyectos_dir(crear=False)),
        "memoria_viva": str(memoria_viva_dir(crear=False)),
        "temporal": str(temporal_dir(crear=False)),
        "banco_medios": str(banco_medios_dir(crear=False)),
        "builds": str(builds_dir(crear=False)),
        "registros": str(registros_dir(crear=False)),
    }


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Muestra las rutas resueltas de Nova.")
    parser.add_argument("--json", action="store_true", help="Imprime la salida en JSON.")
    args = parser.parse_args(argv)
    datos = resumen_rutas()
    if args.json:
        print(json.dumps(datos, ensure_ascii=False, indent=2))
    else:
        for clave, valor in datos.items():
            print(f"{clave}: {valor if valor is not None else '(no disponible)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
