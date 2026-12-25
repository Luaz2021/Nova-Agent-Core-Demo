"""Trabajador OpenRouter 'Cerebro sin manos' para Nova (herramienta oficial, 02/12/2026).

Envia encargos acotados a OpenRouter (gratis por defecto) pasando el escudo anti-fugas
y aplica cambios en disco SOLO via nova_core.orquestador (reemplazo, freno 35%, linter).

Salvaguardas:
- Zonas protegidas: no acepta --proyecto en el nucleo de Nova ni en rutas con "vault".
- Privacidad: los modelos :free pueden registrar prompts; se bloquean en proyectos de cliente/trabajo.
- Rollback por defecto: si un intento falla se deja todo como estaba (solo --no-revertir lo evita).
- El test solo se ejecuta en scratch/zona_pruebas o con --confio-en-el-test.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

NOVA_HOME = Path.home() / ".gemini"
_RAIZ = Path(__file__).resolve().parents[2]  # instalada: ~/.gemini/antigravity; repo: la raiz
_NUCLEO = next((d for d in (_RAIZ / "nova_core", _RAIZ.parent / "nova_core") if d.is_dir()), NOVA_HOME / "nova_core")
sys.path[:0] = [str(_NUCLEO), str(_RAIZ / "scripts"), str(_RAIZ / "herramientas" / "nube")]

import nova_external_shield as shield  # noqa: E402
import orquestador  # noqa: E402

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
# Ruta del log de gasto: parametrizable (los tests la sustituyen por un temporal).
# Registros: los que diga nova_rutas.registros_dir; plan B: la carpeta local de siempre
try:
    import nova_rutas as _nova_rutas_reg

    _REG_DIR = _nova_rutas_reg.registros_dir(crear=True)
except Exception:
    _REG_DIR = Path.home() / ".gemini" / "antigravity" / "memory" / "registros"
LOG_GASTO = _REG_DIR / "or_worker_gasto.jsonl"

MARCA_CONFIDENCIAL = ".nova_confidencial"
RE_TIPO_CONFIDENCIAL = re.compile(r"\*\*Tipo:\*\*\s*(cliente|trabajo)\b", re.IGNORECASE)
CARPETAS_PRUEBAS = {"scratch", "zona_pruebas"}

ESCALERA = {
    "gratis": [
        "google/gemma-4-31b-it:free",
        "nvidia/nemotron-3.5-super-vl:free",
        "baidu/ernie-5.5-flash-preview:free",
        "openrouter/free",
    ],
    "barato": [
        "deepseek/deepseek-v4.1-flash",
        "qwen/qwen3-coder-30b-a3b-instruct",
        "moonshotai/kimi-k2.7-code",
    ],
    "pro": [
        "moonshotai/kimi-k3.1-pro",
        "deepseek/deepseek-v4-pro-0813",
    ],
}

SYSTEM_CEREBRO = (
    "Eres un programador ejecutor sin acceso directo a disco ni terminal. "
    "Responde SOLO con un objeto JSON valido (sin markdown ni texto fuera del JSON) usando uno de estos formatos:\n"
    "1) Editar archivos existentes por reemplazo exacto (maximo 35% de lineas por archivo): "
    '{"modo":"editar","cambios":[{"archivo":"ruta/relativa.py","texto_viejo":"...","texto_nuevo":"..."}]}\n'
    "2) Crear un archivo nuevo que no existe: "
    '{"modo":"crear","archivo":"ruta/relativa.py","contenido":"..."}\n'
    '3) Responder sin tocar archivos: {"modo":"respuesta","texto":"..."}\n'
    "Reglas: codigo limpio, funciones cortas, early return, sin inventar librerias ni claves."
)


# ---------- Zonas protegidas y privacidad ----------


def zona_protegida(proyecto: Path) -> str | None:
    """Devuelve el motivo si el proyecto cae en una zona donde este trabajador no puede actuar."""
    ruta = proyecto.resolve()
    home = NOVA_HOME.resolve()
    if ruta == home:
        return "la raiz de NOVA_HOME"
    for sub in ("nova_core", "config"):
        base = home / sub
        if ruta == base or ruta.is_relative_to(base):
            return f"NOVA_HOME/{sub}"
    if any("vault" in parte.lower() for parte in ruta.parts):
        return "una ruta con 'vault'"
    # es_protegido solo mira los PADRES de la ruta: se le pasa un archivo hipotetico dentro del proyecto
    # para que tambien cuente la marca .nova_protegido puesta en la propia raiz del proyecto.
    if orquestador.es_protegido(ruta / "_archivo"):
        return "una carpeta protegida por el orquestador (.nova_protegido o clones_web)"
    return None


def proyecto_confidencial(proyecto: Path) -> str | None:
    """Devuelve el motivo si el proyecto (o un padre) es de cliente/trabajo, o None si no consta."""
    ruta = proyecto.resolve()
    for carpeta in [ruta, *ruta.parents]:
        if (carpeta / MARCA_CONFIDENCIAL).exists():
            return f"existe {MARCA_CONFIDENCIAL} en {carpeta}"
        agents = carpeta / "AGENTS.md"
        if not agents.is_file():
            continue
        try:
            texto = agents.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        m = RE_TIPO_CONFIDENCIAL.search(texto)
        if m:
            return f"{agents} declara **Tipo:** {m.group(1).lower()}"
    return None


def test_permitido(proyecto: Path, confio_en_el_test: bool) -> bool:
    """El test (comando arbitrario) solo corre con confianza explicita o en zona de pruebas."""
    if confio_en_el_test:
        return True
    return any(p.lower() in CARPETAS_PRUEBAS for p in proyecto.resolve().parts)


# ---------- Modelos ----------


def es_modelo_gratis(modelo: str) -> bool:
    """Devuelve True solo si el slug pertenece al nivel gratuito de OpenRouter."""
    return modelo == "openrouter/free" or modelo.endswith(":free")


def resolver_modelos(
    tier: str,
    modelo: str | None,
    permitir_pago: bool,
    confidencial: str | None = None,
) -> list[str]:
    """Valida la lista de candidatos: sin pago sin permiso y sin tier gratis en proyectos confidenciales."""
    candidatos = [modelo] if modelo else list(ESCALERA[tier])
    if confidencial:
        gratis = [m for m in candidatos if es_modelo_gratis(m)]
        if gratis:
            raise ValueError(
                f"PRIVACIDAD: proyecto de cliente/trabajo ({confidencial}). Los modelos gratuitos "
                f"({gratis[0]}) pueden registrar los prompts, asi que no se usan aqui. "
                "Usa un modelo de pago (--tier barato|pro con --permitir-pago) o trabaja en local."
            )
    if not permitir_pago:
        de_pago = [m for m in candidatos if not es_modelo_gratis(m)]
        if de_pago:
            raise ValueError(
                f"Bloqueado por seguridad de gasto ({de_pago[0]}). "
                "Usa --tier gratis o anade --permitir-pago."
            )
    return candidatos


# ---------- Contexto y red ----------


def _resolver_ruta_segura(proyecto: Path, rel: str) -> Path:
    """Impide escapes fuera de la carpeta del proyecto."""
    raiz = proyecto.resolve()
    destino = (raiz / rel).resolve()
    if destino != raiz and not destino.is_relative_to(raiz):
        raise ValueError(f"Ruta fuera del proyecto bloqueada: {rel}")
    return destino


def _leer_contexto_archivos(proyecto: Path, archivos: list[str]) -> str:
    """Carga solo los archivos indicados y verifica que no contengan secretos."""
    bloques: list[str] = []
    for rel in archivos:
        ruta = _resolver_ruta_segura(proyecto, rel)
        if not ruta.is_file():
            raise FileNotFoundError(f"Archivo de contexto no encontrado: {rel}")
        contenido = ruta.read_text(encoding="utf-8", errors="replace")
        sensible, motivo = shield.es_contenido_sensible(contenido)
        if sensible:
            raise ValueError(f"Cortafuegos bloqueo {rel}: {motivo}")
        bloques.append(f"=== {rel} ===\n{contenido}")
    return "\n\n".join(bloques)


def _extraer_json(texto: str) -> dict:
    """Extrae el primer objeto JSON valido aunque el modelo devuelva cercas markdown."""
    limpio = texto.strip()
    if limpio.startswith("```"):
        lineas = limpio.splitlines()
        if len(lineas) >= 3:
            limpio = "\n".join(lineas[1:-1]).strip()
    inicio, fin = limpio.find("{"), limpio.rfind("}")
    if inicio == -1 or fin == -1 or fin <= inicio:
        raise ValueError("La respuesta del modelo no contiene un objeto JSON valido.")
    return json.loads(limpio[inicio : fin + 1])


def _llamar_openrouter(
    modelo: str,
    mensajes: list[dict[str, str]],
    api_key: str,
    max_tokens: int = 4096,
    timeout: int = 60,
) -> tuple[dict | None, str | None]:
    """Ejecuta una llamada al endpoint OpenAI-compatible de OpenRouter."""
    payload = {
        "model": modelo,
        "messages": mensajes,
        "temperature": 0.15,
        "max_tokens": max_tokens,
        "usage": {"include": True},  # OpenRouter devuelve el coste real en usage.cost
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://nova-agent.local",
        "X-Title": "Nova OpenRouter Worker",
    }
    req = urllib.request.Request(
        OPENROUTER_CHAT_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8")), None
    except urllib.error.HTTPError as exc:
        detalle = exc.read().decode("utf-8", errors="replace")[:240]
        return None, f"HTTP {exc.code}: {detalle}"
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        return None, str(exc)


def _registrar_gasto(modelo: str, usage: dict, ok: bool) -> None:
    """Guarda telemetria local de tokens y coste sin exponer prompts ni claves."""
    fila = {
        "t": time.strftime("%Y-%m-%d %H:%M:%S"),
        "modelo": modelo,
        "ok": ok,
        "prompt_tokens": usage.get("prompt_tokens", 0),
        "completion_tokens": usage.get("completion_tokens", 0),
        "cost_usd": usage.get("cost", 0.0),
    }
    try:
        LOG_GASTO.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_GASTO, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
    except OSError:
        pass  # la telemetria nunca debe tumbar un encargo


# ---------- Aplicar, verificar y deshacer ----------


def _rutas_objetivo(proyecto: Path, plan: dict) -> list[Path]:
    """Rutas que el plan va a tocar (valida de antemano que ninguna se sale del proyecto)."""
    modo = plan.get("modo")
    if modo == "crear":
        return [_resolver_ruta_segura(proyecto, str(plan.get("archivo") or "").strip())]
    if modo == "editar" and isinstance(plan.get("cambios"), list):
        return [
            _resolver_ruta_segura(proyecto, str(c.get("archivo") or "").strip())
            for c in plan["cambios"]
            if isinstance(c, dict)
        ]
    return []


def _instantanea(rutas: list[Path]) -> dict[Path, bytes | None]:
    """Estado exacto previo de cada archivo (None si no existia) para poder deshacer."""
    return {r: (r.read_bytes() if r.is_file() else None) for r in rutas}


def _restaurar(snap: dict[Path, bytes | None]) -> None:
    """Deja cada archivo como estaba: restaura bytes o borra lo que se creo."""
    for ruta, datos in snap.items():
        if datos is None:
            ruta.unlink(missing_ok=True)
        elif not ruta.is_file() or ruta.read_bytes() != datos:
            ruta.write_bytes(datos)


def _aplicar_plan(proyecto: Path, plan: dict, solo_propuesta: bool) -> dict:
    """Aplica las ediciones o creaciones propuestas a traves de orquestador.py."""
    modo = plan.get("modo")
    if modo == "respuesta":
        return {
            "ok": True,
            "modo": "respuesta",
            "texto": plan.get("texto", ""),
            "tocados": [],
        }

    if modo == "crear":
        rel = str(plan.get("archivo") or "").strip()
        destino = _resolver_ruta_segura(proyecto, rel)
        if solo_propuesta:
            return {
                "ok": True,
                "modo": "propuesta_crear",
                "archivo": str(destino),
                "tocados": [],
            }
        res = orquestador.crear_archivo(str(destino), str(plan.get("contenido") or ""))
        return {
            **res,
            "modo": "crear",
            "tocados": [str(destino)] if res.get("ok") else [],
        }

    if modo != "editar":
        return {
            "ok": False,
            "error": f"Modo desconocido en JSON del modelo: {modo}",
            "tocados": [],
        }

    cambios = plan.get("cambios") or []
    if not isinstance(cambios, list) or not cambios:
        return {
            "ok": False,
            "error": "El modo 'editar' requiere una lista 'cambios' no vacia.",
            "tocados": [],
        }

    if solo_propuesta:
        rutas = [
            str(_resolver_ruta_segura(proyecto, str(c.get("archivo") or "")))
            for c in cambios
        ]
        return {
            "ok": True,
            "modo": "propuesta_editar",
            "cambios": cambios,
            "archivos": rutas,
            "tocados": [],
        }

    resultados, tocados, todo_ok = [], [], True
    for cambio in cambios:
        rel = str(cambio.get("archivo") or "").strip()
        destino = _resolver_ruta_segura(proyecto, rel)
        res = orquestador.editar_archivo(
            str(destino),
            str(cambio.get("texto_viejo") or ""),
            str(cambio.get("texto_nuevo") or ""),
        )
        resultados.append({"archivo": rel, **res})
        if res.get("ok"):
            tocados.append(str(destino))
        else:
            todo_ok = False
    return {
        "ok": todo_ok,
        "modo": "editar",
        "resultados": resultados,
        "tocados": tocados,
    }


def _errores_lint(aplicado: dict) -> list[dict]:
    """Avisos de severidad 'error' tanto en modo editar (resultados) como crear (nivel superior)."""
    avisos = list(aplicado.get("avisos", []))
    for r in aplicado.get("resultados", []):
        avisos.extend(r.get("avisos", []))
    return [a for a in avisos if a.get("severidad") == "error"]


def _terminal(comando: str) -> list[str]:
    """PowerShell en Windows, bash en macOS y Linux."""
    if os.name == "nt":
        return ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", comando]
    return ["bash", "-lc", comando]


def _clave() -> str:
    """OPENROUTER_API_KEY del entorno o de ~/.gemini/config/secrets.env (scripts/nova_claves.py). Vacia si no hay."""
    valor = os.environ.get("OPENROUTER_API_KEY", "")
    if not valor:
        try:
            import nova_claves

            valor = nova_claves.clave("OPENROUTER_API_KEY") or ""
        except Exception:  # version antigua sin clave(): vale con el entorno
            valor = ""
    return valor.strip()


def _ejecutar_test(proyecto: Path, comando: str, timeout: int = 90) -> tuple[bool, str]:
    """Corre el comando de verificacion dentro del proyecto sin abrir ventana."""
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        proc = subprocess.run(
            _terminal(comando),
            cwd=proyecto,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=flags,
        )
    except subprocess.TimeoutExpired:
        return False, f"El test supero el tiempo maximo ({timeout} s) y se cancelo."
    except OSError as exc:
        return False, f"No se pudo lanzar el test: {exc}"
    salida = (proc.stdout + "\n" + proc.stderr).strip()
    return proc.returncode == 0, salida[-2000:]


def _mensajes(tarea: str, contexto: str, nota_fallo: str | None) -> list[dict[str, str]]:
    """Prompt completo con el contexto recien leido de disco y, si procede, el fallo anterior."""
    prompt = f"Tarea:\n{tarea}\n\nArchivos del proyecto:\n{contexto or '(ninguno)'}"
    if nota_fallo:
        prompt += (
            f"\n\nEl intento anterior fallo y se deshizo (los archivos de arriba estan en su "
            f"estado original): {nota_fallo[:1000]}\nCorrige devolviendo SOLO JSON."
        )
    return [
        {"role": "system", "content": SYSTEM_CEREBRO},
        {"role": "user", "content": prompt},
    ]


def ejecutar_encargo(
    proyecto: Path,
    tarea: str,
    archivos: list[str],
    tier: str = "gratis",
    modelo: str | None = None,
    permitir_pago: bool = False,
    solo_propuesta: bool = False,
    test_cmd: str | None = None,
    reintentos: int = 1,
    revertir_si_falla: bool = True,
    confio_en_el_test: bool = False,
) -> dict:
    """Orquesta envio seguro, failover de modelos, edicion controlada y verificacion."""
    proyecto = Path(proyecto)
    zona = zona_protegida(proyecto)
    if zona:
        return {
            "ok": False,
            "bloqueado": True,
            "error": f"--proyecto prohibido: {proyecto} es {zona}.",
        }

    sensible, motivo = shield.es_contenido_sensible(tarea)
    if sensible:
        return {
            "ok": False,
            "bloqueado": True,
            "error": f"Cortafuegos bloqueo la tarea: {motivo}",
        }

    try:
        candidatos = resolver_modelos(
            tier, modelo, permitir_pago, proyecto_confidencial(proyecto)
        )
        _leer_contexto_archivos(proyecto, archivos)  # validacion previa (escudo, rutas)
    except (ValueError, FileNotFoundError) as exc:
        return {"ok": False, "bloqueado": True, "error": str(exc)}

    api_key = _clave()
    if not api_key:
        return {
            "ok": False,
            "sin_clave": True,
            "aviso": "OpenRouter esta apagado: no hay OPENROUTER_API_KEY. No se ha enviado ni cambiado nada. Es opcional: "
            "la clave gratis se saca en https://openrouter.ai/keys y se guarda con scripts/nova_claves.py --servicio "
            "openrouter. Mientras tanto, hazlo tu directamente.",
        }

    ejecutar_test = bool(test_cmd) and not solo_propuesta and test_permitido(
        proyecto, confio_en_el_test
    )
    test_omitido = bool(test_cmd) and not solo_propuesta and not ejecutar_test

    ultimo_error = "Sin respuesta de modelos"
    nota_fallo: str | None = None
    for candidato in candidatos:
        for vuelta in range(max(1, reintentos + 1)):
            try:
                contexto = _leer_contexto_archivos(proyecto, archivos)  # siempre desde disco
            except (ValueError, FileNotFoundError) as exc:
                return {"ok": False, "bloqueado": True, "error": str(exc)}
            mensajes = _mensajes(tarea, contexto, nota_fallo)

            data, err = _llamar_openrouter(candidato, mensajes, api_key)
            if err or not data or not data.get("choices"):
                ultimo_error = f"{candidato}: {err}"
                _registrar_gasto(candidato, {}, False)
                break  # pasa al siguiente modelo de la escalera (429 / caido)

            uso = data.get("usage") or {}
            contenido = data["choices"][0]["message"]["content"]
            try:
                plan = _extraer_json(contenido)
                rutas = _rutas_objetivo(proyecto, plan)  # valida que no se salgan del proyecto
            except (ValueError, json.JSONDecodeError) as exc:
                ultimo_error = f"{candidato}: JSON invalido o ruta no permitida ({exc})"
                _registrar_gasto(candidato, uso, False)
                nota_fallo = ultimo_error
                continue

            snap = _instantanea([] if solo_propuesta else rutas)
            aplicado = _aplicar_plan(proyecto, plan, solo_propuesta)
            _registrar_gasto(candidato, uso, bool(aplicado.get("ok")))
            errores_lint = _errores_lint(aplicado)
            test_ok, test_out = (True, "")
            if (
                aplicado.get("ok")
                and not errores_lint
                and ejecutar_test
                and aplicado.get("tocados")
            ):
                test_ok, test_out = _ejecutar_test(proyecto, str(test_cmd))

            if aplicado.get("ok") and not errores_lint and test_ok:
                res = {
                    "ok": True,
                    "modelo": candidato,
                    "vuelta": vuelta + 1,
                    "usage": uso,
                    "aplicado": aplicado,
                    "test_ok": test_ok,
                    "test_salida": test_out,
                }
                if test_omitido and aplicado.get("tocados"):
                    res["test_omitido"] = True
                    res["aviso"] = (
                        "El test NO se ejecuto (proyecto fuera de scratch/zona_pruebas y sin "
                        "--confio-en-el-test). Nova debe revisar el diff antes de darlo por bueno."
                    )
                return res

            ultimo_error = (
                f"Lint errores={errores_lint}; test_ok={test_ok}; aplicado={aplicado}"
            )
            if revertir_si_falla:
                _restaurar(snap)
                aplicado["revertido"] = True
            nota_fallo = ultimo_error
            if vuelta < reintentos:
                continue
            break

    return {"ok": False, "error": ultimo_error}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Trabajador OpenRouter 'Cerebro sin manos'"
    )
    parser.add_argument("--proyecto", required=True, help="Carpeta raiz del proyecto")
    parser.add_argument("--tarea", required=True, help="Instruccion acotada")
    parser.add_argument(
        "--archivo",
        action="append",
        default=[],
        help="Archivo relativo de contexto (repetible)",
    )
    parser.add_argument("--tier", choices=list(ESCALERA.keys()), default="gratis")
    parser.add_argument(
        "--modelo", default=None, help="Slug exacto de OpenRouter (opcional)"
    )
    parser.add_argument(
        "--permitir-pago", action="store_true", help="Autoriza modelos de pago"
    )
    parser.add_argument(
        "--solo-propuesta", action="store_true", help="No escribe en disco"
    )
    parser.add_argument(
        "--test", dest="test_cmd", default=None, help="Comando de test (PowerShell en Windows, bash en macOS/Linux)"
    )
    parser.add_argument(
        "--confio-en-el-test",
        action="store_true",
        help="Permite ejecutar --test fuera de scratch/zona_pruebas (el comando corre tal cual)",
    )
    parser.add_argument(
        "--reintentos", type=int, default=1, help="Reintentos tras error de lint/test"
    )
    parser.add_argument(
        "--no-revertir",
        action="store_true",
        help="SOLO para depurar: no deshace los cambios cuando un intento falla",
    )
    parser.add_argument(
        "--revertir-si-falla", action="store_true", help=argparse.SUPPRESS
    )  # obsoleto: ahora es el comportamiento por defecto
    args = parser.parse_args()

    res = ejecutar_encargo(
        proyecto=Path(args.proyecto),
        tarea=args.tarea,
        archivos=args.archivo,
        tier=args.tier,
        modelo=args.modelo,
        permitir_pago=args.permitir_pago,
        solo_propuesta=args.solo_propuesta,
        test_cmd=args.test_cmd,
        reintentos=args.reintentos,
        revertir_si_falla=not args.no_revertir,
        confio_en_el_test=args.confio_en_el_test,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    sys.exit(0 if res.get("ok") or res.get("sin_clave") else 1)  # sin clave avisa, no es un fallo


if __name__ == "__main__":
    main()
