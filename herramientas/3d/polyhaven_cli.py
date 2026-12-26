#!/usr/bin/env python3
"""Cliente CLI ligero para la API publica de Poly Haven (CC0, sin API key).

Uso:
  <PYTHON> polyhaven_cli.py categorias hdris
  <PYTHON> polyhaven_cli.py buscar --tipo textures --query wood --limite 10
  <PYTHON> polyhaven_cli.py info studio_small_09
  <PYTHON> polyhaven_cli.py descargar studio_small_09 --tipo hdris --res 1k --formato hdr --salida ./assets
  (opcional: --incluir-dependencias, --saltar-existentes)

Seguridad: el asset_id solo admite [A-Za-z0-9_-] y ninguna ruta de 'include' puede salir de la
carpeta del asset (se rechazan '..', rutas absolutas y unidades). Las descargas van por bloques a
un archivo .part que se renombra al terminar.
"""

from __future__ import annotations

import argparse
import json
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE_URL = "https://api.polyhaven.com"
USER_AGENT = "Nova-PolyHaven-CLI/1.1 (herramienta local; +https://polyhaven.com)"
ASSET_ID_RE = re.compile(r"^[A-Za-z0-9_\-]+$")
TAM_BLOQUE = 256 * 1024
TIPOS_VALIDOS = ("hdris", "textures", "models")


def _get_json(ruta: str) -> dict:
    url = f"{BASE_URL}{ruta}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"[error] HTTP {exc.code} al consultar {url}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"[error] Sin conexion con {url}: {exc.reason}") from exc
    except (socket.timeout, TimeoutError) as exc:
        raise SystemExit(f"[error] Tiempo de espera agotado con {url}") from exc
    except json.JSONDecodeError as exc:
        raise SystemExit(f"[error] Respuesta no valida (no es JSON) de {url}") from exc


def _validar_asset_id(asset_id: str) -> str:
    if not isinstance(asset_id, str) or not ASSET_ID_RE.fullmatch(asset_id):
        raise SystemExit(f"[error] asset_id invalido: {asset_id!r} (solo letras, numeros, '_' y '-').")
    return asset_id


def _ruta_segura(carpeta: Path, rel_path: str) -> Path:
    """Resuelve rel_path dentro de carpeta; aborta si intenta salir de ella."""
    if not isinstance(rel_path, str) or not rel_path.strip():
        raise SystemExit(f"[error] Ruta de archivo vacia o no valida: {rel_path!r}")
    if ":" in rel_path or rel_path.startswith(("/", "\\")) or "\x00" in rel_path:
        raise SystemExit(f"[error] Ruta rechazada (absoluta, unidad o caracter no permitido): {rel_path!r}")
    partes = re.split(r"[\\/]+", rel_path)
    if any(p == ".." for p in partes):
        raise SystemExit(f"[error] Ruta rechazada (contiene '..'): {rel_path!r}")
    base = carpeta.resolve()
    destino = (base / rel_path).resolve()
    if destino == base or not destino.is_relative_to(base):
        raise SystemExit(f"[error] Ruta rechazada (sale de la carpeta del asset): {rel_path!r}")
    return destino


def _validar_url(url: str) -> str:
    if not isinstance(url, str) or urllib.parse.urlparse(url).scheme != "https":
        raise SystemExit(f"[error] URL de descarga no valida (se exige https): {url!r}")
    return url


def _descargar_archivo(url: str, destino: Path) -> int:
    """Descarga por bloques a destino+'.part' y renombra al terminar. Devuelve bytes escritos."""
    _validar_url(url)
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_name(destino.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    total = 0
    try:
        with urllib.request.urlopen(req, timeout=60) as resp, open(parcial, "wb") as fh:
            while True:
                bloque = resp.read(TAM_BLOQUE)
                if not bloque:
                    break
                fh.write(bloque)
                total += len(bloque)
        parcial.replace(destino)
    except urllib.error.HTTPError as exc:
        parcial.unlink(missing_ok=True)
        raise SystemExit(f"[error] HTTP {exc.code} al descargar {url}") from exc
    except urllib.error.URLError as exc:
        parcial.unlink(missing_ok=True)
        raise SystemExit(f"[error] Sin conexion al descargar {url}: {exc.reason}") from exc
    except (socket.timeout, TimeoutError) as exc:
        parcial.unlink(missing_ok=True)
        raise SystemExit(f"[error] Tiempo de espera agotado al descargar {url}") from exc
    except OSError as exc:
        parcial.unlink(missing_ok=True)
        raise SystemExit(f"[error] No se pudo escribir {destino}: {exc}") from exc
    return total


def cmd_categorias(args: argparse.Namespace) -> None:
    datos = _get_json(f"/categories/{args.tipo}")
    if args.json:
        print(json.dumps(datos, ensure_ascii=False, indent=2))
        return
    ordenado = sorted(datos.items(), key=lambda kv: kv[1], reverse=True)
    print(f"Categorias en Poly Haven ({args.tipo}) - total {len(ordenado)}:")
    for nombre, cantidad in ordenado[: args.limite]:
        print(f"  - {nombre}: {cantidad}")


def cmd_buscar(args: argparse.Namespace) -> None:
    ruta = f"/assets?t={urllib.parse.quote(args.tipo)}"
    if args.categoria:
        ruta += f"&c={urllib.parse.quote(args.categoria)}"
    datos = _get_json(ruta)
    q = (args.query or "").strip().lower()
    coincidencias = []
    for asset_id, meta in datos.items():
        nombre = str(meta.get("name", ""))
        tags = " ".join(meta.get("tags", []))
        cats = " ".join(meta.get("categories", []))
        texto = f"{asset_id} {nombre} {tags} {cats}".lower()
        if not q or q in texto:
            coincidencias.append(
                {
                    "id": asset_id,
                    "name": nombre,
                    "categories": meta.get("categories", []),
                    "download_count": meta.get("download_count", 0),
                }
            )
    coincidencias.sort(key=lambda x: x["download_count"], reverse=True)
    recorte = coincidencias[: args.limite]
    if args.json:
        print(json.dumps(recorte, ensure_ascii=False, indent=2))
        return
    print(
        f"Resultados Poly Haven ({args.tipo}) para '{args.query or '*'}': "
        f"{len(recorte)} de {len(coincidencias)}"
    )
    for item in recorte:
        cats = ", ".join(item["categories"][:3])
        print(f"  - {item['id']} | {item['name']} [{cats}] (descargas: {item['download_count']})")


def cmd_info(args: argparse.Namespace) -> None:
    _validar_asset_id(args.asset_id)
    info = _get_json(f"/info/{urllib.parse.quote(args.asset_id)}")
    files = _get_json(f"/files/{urllib.parse.quote(args.asset_id)}")
    resumen = {
        "id": args.asset_id,
        "name": info.get("name"),
        "type": info.get("type"),
        "categories": info.get("categories", []),
        "tags": info.get("tags", []),
        "authors": info.get("authors", {}),
        "files_keys": sorted(files.keys()),
    }
    if args.json:
        print(json.dumps(resumen, ensure_ascii=False, indent=2))
        return
    print(f"Asset: {resumen['id']} ({resumen['name']})")
    print(f"Categorias: {', '.join(resumen['categories'])}")
    print(f"Tags: {', '.join(resumen['tags'][:10])}")
    print(f"Claves en /files: {', '.join(resumen['files_keys'])}")


def _extraer_descarga(files: dict, tipo: str, res: str, formato: str) -> tuple[str, dict]:
    if tipo == "hdris":
        bloque = files.get("hdri", {}).get(res, {}).get(formato)
        if not bloque or "url" not in bloque:
            disponibles = list(files.get("hdri", {}).keys())
            raise SystemExit(
                f"[error] No existe HDRI res='{res}' formato='{formato}'. Resoluciones: {disponibles}"
            )
        return bloque["url"], bloque.get("include", {})
    if tipo in ("textures", "models"):
        bloque = files.get(formato, {}).get(res, {}).get(formato)
        if not bloque or "url" not in bloque:
            formatos = [k for k in files.keys() if k not in ("tonemapped", "nor_gl", "nor_dx")]
            raise SystemExit(
                f"[error] No existe {tipo} formato='{formato}' res='{res}'. Claves: {formatos[:10]}"
            )
        return bloque["url"], bloque.get("include", {})
    raise SystemExit(f"[error] Tipo no soportado: {tipo}")


def cmd_descargar(args: argparse.Namespace) -> None:
    _validar_asset_id(args.asset_id)
    files = _get_json(f"/files/{urllib.parse.quote(args.asset_id)}")
    formato = args.formato
    if not formato:
        formato = {"hdris": "hdr", "textures": "blend", "models": "gltf"}[args.tipo]
    url_principal, includes = _extraer_descarga(files, args.tipo, args.res, formato)
    carpeta = Path(args.salida) / args.asset_id
    nombre_principal = Path(urllib.parse.urlparse(url_principal).path).name
    dest_principal = _ruta_segura(carpeta, nombre_principal)
    # Validar TODAS las rutas antes de descargar nada
    pendientes: list[tuple[str, Path]] = [(url_principal, dest_principal)]
    if args.incluir_dependencias and isinstance(includes, dict):
        for rel_path, meta in includes.items():
            if isinstance(meta, dict) and "url" in meta:
                pendientes.append((meta["url"], _ruta_segura(carpeta, rel_path)))
    bytes_total = 0
    descargados = []
    saltados = 0
    for url, destino in pendientes:
        if args.saltar_existentes and destino.exists() and destino.stat().st_size > 0:
            saltados += 1
            descargados.append(str(destino))
            continue
        bytes_total += _descargar_archivo(url, destino)
        descargados.append(str(destino))
    extra = f" ({saltados} ya existian)" if saltados else ""
    print(
        f"[ok] {args.asset_id} ({args.tipo}, {args.res}, {formato}) -> "
        f"{len(descargados)} archivo(s), {bytes_total} bytes en {carpeta}{extra}"
    )
    for ruta in descargados:
        print(f"  - {ruta}")


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="CLI 0-tokens para buscar y descargar assets CC0 de Poly Haven."
    )
    sub = parser.add_subparsers(dest="orden", required=True)

    p_cat = sub.add_parser("categorias", help="Lista categorias disponibles.")
    p_cat.add_argument("tipo", choices=TIPOS_VALIDOS)
    p_cat.add_argument("--limite", type=int, default=20)
    p_cat.add_argument("--json", action="store_true")
    p_cat.set_defaults(func=cmd_categorias)

    p_bus = sub.add_parser("buscar", help="Busca assets por tipo y texto.")
    p_bus.add_argument("--tipo", choices=TIPOS_VALIDOS, required=True)
    p_bus.add_argument("--query", default="")
    p_bus.add_argument("--categoria", default="")
    p_bus.add_argument("--limite", type=int, default=15)
    p_bus.add_argument("--json", action="store_true")
    p_bus.set_defaults(func=cmd_buscar)

    p_inf = sub.add_parser("info", help="Muestra metadatos y formatos de un asset.")
    p_inf.add_argument("asset_id")
    p_inf.add_argument("--json", action="store_true")
    p_inf.set_defaults(func=cmd_info)

    p_des = sub.add_parser("descargar", help="Descarga un asset CC0 y opcionalmente sus dependencias.")
    p_des.add_argument("asset_id")
    p_des.add_argument("--tipo", choices=TIPOS_VALIDOS, required=True)
    p_des.add_argument("--res", default="1k", help="1k, 2k, 4k, 8k")
    p_des.add_argument("--formato", default="", help="hdr, exr, blend, gltf, fbx")
    p_des.add_argument("--salida", required=True, help="Carpeta destino")
    p_des.add_argument("--incluir-dependencias", action="store_true")
    p_des.add_argument("--saltar-existentes", action="store_true", help="No vuelve a bajar archivos que ya existen.")
    p_des.set_defaults(func=cmd_descargar)

    return parser


def main() -> None:
    parser = construir_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
