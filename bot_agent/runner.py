"""Runner de bots: subprocesos aislados con timeout y captura de logs.

Ejecuta cada bot como subprocess en su propio proceso, con:
- timeout estricto (mata el proceso colgado)
- captura de stdout/stderr línea a línea (para job_log)
- resultado final (exit_code, duración, resumen de error)
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Optional

logger = logging.getLogger("bot_agent.runner")


@dataclass
class JobSpec:
    """Definición de un trabajo a ejecutar."""

    execution_id: str
    command: list[str]
    params: dict = field(default_factory=dict)
    timeout_sec: int = 300


@dataclass
class JobResult:
    """Resultado final de una ejecución."""

    execution_id: str
    status: str  # SUCCEEDED | FAILED | TIMEOUT | CANCELLED
    exit_code: Optional[int] = None
    duration_sec: float = 0.0
    error_summary: Optional[str] = None


LogCallback = Callable[[str, str], Awaitable[None]]  # (source, message)


def build_command(spec: JobSpec) -> list[str]:
    """Construye el comando final: inyecta params como argumento --params '<json>'.

    Sin shell: create_subprocess_exec recibe la lista tal cual, evitando
    problemas de quoting entre POSIX y Windows.
    """
    params_json = json.dumps(spec.params, ensure_ascii=False)
    return [*spec.command, "--params", params_json]


async def run_job(
    spec: JobSpec,
    on_log: LogCallback,
    workdir: Optional[str] = None,
    cancellation_event: Optional[asyncio.Event] = None,
) -> JobResult:
    """Ejecuta un bot y emite logs línea a línea por el callback.

    El callback `on_log(source, message)` debe devolver un awaitable
    (normalmente envía job_log por WebSocket).
    """
    started = time.monotonic()
    final_command = build_command(spec)

    proc = await asyncio.create_subprocess_exec(
        *final_command,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workdir,
    )

    async def _pump(stream, source: str) -> None:
        while True:
            raw = await stream.readline()
            if not raw:
                break
            line = raw.decode("utf-8", errors="replace").rstrip()
            if line:
                await on_log(source, line)

    pump_out = asyncio.create_task(_pump(proc.stdout, "stdout"))
    pump_err = asyncio.create_task(_pump(proc.stderr, "stderr"))

    try:
        done, _pending = await asyncio.wait(
            {asyncio.create_task(proc.wait()),
             asyncio.create_task(_wait_cancel(cancellation_event))},
            timeout=spec.timeout_sec,
            return_when=asyncio.FIRST_COMPLETED,
        )
        duration = round(time.monotonic() - started, 3)

        if any(isinstance(t.result() if not t.cancelled() else None, str) for t in done
               if not t.cancelled()):
            # cancellation_event disparado
            proc.kill()
            await proc.wait()
            await on_log("system", f"[runner] Ejecución {spec.execution_id} cancelada")
            return JobResult(spec.execution_id, "CANCELLED", duration_sec=duration)

        if not done:
            # timeout
            proc.kill()
            await proc.wait()
            await on_log("system", f"[runner] TIMEOUT a los {spec.timeout_sec}s")
            return JobResult(
                spec.execution_id, "TIMEOUT", duration_sec=duration,
                error_summary=f"Proceso excedió timeout de {spec.timeout_sec}s",
            )

        exit_code = proc.returncode
        await pump_out
        await pump_err
        status = "SUCCEEDED" if exit_code == 0 else "FAILED"
        return JobResult(
            spec.execution_id, status, exit_code=exit_code, duration_sec=duration,
            error_summary=None if exit_code == 0 else f"exit_code={exit_code}",
        )

    except Exception as exc:  # noqa: BLE001
        proc.kill()
        await proc.wait()
        return JobResult(
            spec.execution_id, "FAILED",
            duration_sec=round(time.monotonic() - started, 3),
            error_summary=f"runner_error: {exc}",
        )


async def _wait_cancel(event: Optional[asyncio.Event]) -> Optional[str]:
    """Espera el evento de cancelación; devuelve 'cancelled' si ocurre."""
    if event is None:
        await asyncio.Future()  # espera indefinida
    await event.wait()
    return "cancelled"