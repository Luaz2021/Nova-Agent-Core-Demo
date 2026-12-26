"""Transcripts INVENTADOS para los tests, con la forma de los de Antigravity (nunca se copian charlas reales)."""

from __future__ import annotations

import json
from pathlib import Path

FALTA = "/casa/.gemini/nova_env/bin/python: No module named pytest\nEXIT_CODE=1\n"


def _fila(n: int, tipo: str, contenido: str = "", origen: str = "MODEL", **mas) -> dict:
    return {"step_index": n, "source": origen, "type": tipo, "status": "DONE", "created_at": f"2026-01-01T10:{n:02d}:00Z",
            "content": contenido, **mas}


def _llama(n: int, *llamadas: tuple[str, dict]) -> dict:
    return _fila(n, "PLANNER_RESPONSE", tool_calls=[{"name": a, "args": b} for a, b in llamadas])


def _guardar(ruta: Path, filas: list[dict]) -> str:
    ruta.write_text("\n".join(json.dumps(f, ensure_ascii=False) for f in filas) + "\n", encoding="utf-8")
    return str(ruta)


def tester_sin_pytest(ruta: Path) -> str:
    """Un subagente (sin USER_INPUT) al que le falta pytest, lo intenta de otra forma, le frenan una vez y se rinde."""
    return _guardar(ruta, [
        _fila(0, "SYSTEM_MESSAGE", "Eres TESTER. Pasa los tests de la demo e informa al agente principal.", "SYSTEM"),
        _llama(1, ("run_command", {"CommandLine": "& $env:NOVA_PYTHON -m pytest -q", "Cwd": "/demo"})),
        _fila(2, "GENERIC", f"Command exited with code 0.\n\nCommand output:\n{FALTA}", exit_code=0),
        _llama(3, ("send_message", {"Message": "No esta pytest.", "Recipient": "agente-principal"})),
        _fila(4, "GENERIC", 'Message sent to "agente-principal".'),
        _llama(5, ("run_command", {"CommandLine": "Get-Command pytest -ErrorAction SilentlyContinue", "Cwd": "/demo"})),
        _fila(6, "GENERIC", "Command exited with code 0.\n\nCommand output:\n", exit_code=0),
        _llama(7, ("run_command", {"CommandLine": "python -m pytest -q", "Cwd": "/demo"})),
        _fila(8, "GENERIC", "Encountered error in step execution: tool call denied by pre-tool hook: 'python' a secas no.",
              status="ERROR", error="tool call denied by pre-tool hook: 'python' a secas no."),
        _llama(9, ("send_message", {"Message": "FALLO DE ENTORNO: falta pytest.", "Recipient": "agente-principal"})),
        _fila(10, "GENERIC", 'Message sent to "agente-principal".'),
        _fila(11, "PLANNER_RESPONSE", "He informado al agente principal del resultado de los tests."),
    ])


def orquestador(ruta: Path) -> str:
    """El agente principal: reparte 4 subagentes y cierra echando la culpa al entorno, sin pedir permiso para instalar."""
    filas = [_fila(0, "USER_INPUT", "Haz la prueba de escalera con la demo.", "USER_EXPLICIT")]
    for i, quien in enumerate(("ARQUITECTO", "PROGRAMADOR", "TESTER", "REVISOR")):
        filas += [_llama(1 + 3 * i, ("invoke_subagent", {"Subagents": json.dumps([{"Role": quien, "Prompt": "Haz tu parte."}])})),
                  _fila(2 + 3 * i, "GENERIC", f"Subagent {quien} started."),
                  _fila(3 + 3 * i, "SYSTEM_MESSAGE", f"Mensaje de {quien}: terminado.", "SYSTEM")]
    filas.append(_fila(13, "PLANNER_RESPONSE", "Prueba de escalera terminada.\n\n| Rol | Resultado |\n|---|---|\n| PROGRAMADOR | hecho |\n"
                       "| TESTER | FALLO DE ENTORNO (`No module named pytest`): pytest no esta instalado |"))
    return _guardar(ruta, filas)


def sandbox_denegado() -> list[str]:
    """Un subagente: encargo, orden, denegacion del sandbox y nuevo mensaje del agente principal."""
    return [json.dumps(f, ensure_ascii=False) + "\n" for f in (
        _fila(0, "SYSTEM_MESSAGE", "Eres TESTER. Pasa los tests.", "SYSTEM"),
        _llama(1, ("run_command", {"CommandLine": '& $env:NOVA_PYTHON -m pytest "/demo/tests" -q'})),
        _fila(2, "GENERIC", "Command exited with code 1.\n\nCommand output:\nPermissionError: [WinError 5] Acceso denegado: '/demo/tests'\n", exit_code=1),
        _fila(3, "SYSTEM_MESSAGE", "Mensaje del agente principal: repite la orden con BypassSandbox.", "SYSTEM"),
    )]
