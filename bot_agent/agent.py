"""Bot Agent — cliente WebSocket con reconexión exponencial.

Ciclo de vida:
1. Conecta al Control Room (conexión saliente, el agente siempre inicia).
2. Envía `register` con capacidades (hostname, OS, versión, tags).
3. Envía `heartbeat` cada HEARTBEAT_INTERVAL_SEC (estado + CPU/RAM).
4. Al recibir `run_job`, ejecuta el bot en subproceso aislado y transmite
   `job_log` (stdout/stderr) y `job_result` (estado final).
5. Si cae la conexión, reintenta con backoff exponencial.

Uso:
    uv run python -m bot_agent.agent
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import platform
import sys
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import websockets

import psutil

from .config import agent_settings
from .runner import JobSpec, run_job

logging.basicConfig(
    level=agent_settings.agent_log_level,
    format="%(asctime)s %(levelname)-7s %(name)s | %(message)s",
)
logger = logging.getLogger("bot_agent")


def now_iso() -> str:
    """Timestamp ISO-8601 UTC con zona horaria."""
    return datetime.now(timezone.utc).isoformat()


class BotAgent:
    """Agente liviano que corre en cada VM y es orquestado por el Control Room."""

    def __init__(self) -> None:
        self.ws_url = agent_settings.control_room_ws_url
        self.agent_id = agent_settings.agent_name
        self.tags = [t.strip() for t in agent_settings.agent_tags.split(",") if t.strip()]
        self.ws: Optional[Any] = None
        self.running = True
        self.busy = False
        self.current_execution_id: Optional[str] = None
        self.cancellation_events: Dict[str, asyncio.Event] = {}
        # El runner usa este cwd para los bots: debe existir antes de ejecutar
        os.makedirs(agent_settings.bots_workdir, exist_ok=True)

    # ------------------------------------------------------------------
    # Mensajes hacia el Control Room
    # ------------------------------------------------------------------

    async def send(self, payload: dict) -> None:
        if self.ws is None:
            logger.warning("Sin conexión; mensaje descartado: %s", payload.get("type"))
            return
        await self.ws.send(json.dumps(payload, default=str))

    async def send_register(self) -> None:
        await self.send({
            "type": "register",
            "agent_id": self.agent_id,
            "timestamp": now_iso(),
            "hostname": platform.node(),
            "os": f"{platform.system()} {platform.release()}",
            "version": "1.0.0",
            "tags": self.tags,
        })
        logger.info("register enviado (agent_id=%s, tags=%s)", self.agent_id, self.tags)

    async def send_heartbeat(self) -> None:
        # psutil: CPU y RAM básicas para el panel del Control Room
        proc = psutil.Process()
        await self.send({
            "type": "heartbeat",
            "agent_id": self.agent_id,
            "timestamp": now_iso(),
            "status": "BUSY" if self.busy else "IDLE",
            "cpu_percent": proc.cpu_percent(interval=None),
            "ram_percent": psutil.virtual_memory().percent,
            "execution_id": self.current_execution_id,
        })

    async def send_job_log(self, execution_id: str, level: str, source: str, message: str) -> None:
        await self.send({
            "type": "job_log",
            "agent_id": self.agent_id,
            "timestamp": now_iso(),
            "execution_id": execution_id,
            "level": level,
            "source": source,
            "message": message,
        })

    async def send_job_result(
        self, execution_id: str, status: str, exit_code: Optional[int],
        duration_sec: float, error_summary: Optional[str],
    ) -> None:
        await self.send({
            "type": "job_result",
            "agent_id": self.agent_id,
            "timestamp": now_iso(),
            "execution_id": execution_id,
            "status": status,
            "exit_code": exit_code,
            "duration_sec": duration_sec,
            "error_summary": error_summary,
        })

    # ------------------------------------------------------------------
    # Ejecución de trabajos
    # ------------------------------------------------------------------

    async def handle_run_job(self, data: dict) -> None:
        """Ejecuta un bot recibido por run_job, en una tarea separada."""
        execution_id = data["execution_id"]
        if self.busy:
            # MVP: un agente ejecuta un job a la vez
            await self.send_job_log(
                execution_id, "WARN", "system",
                f"Agente ocupado con {self.current_execution_id}; job rechazado",
            )
            return

        spec = JobSpec(
            execution_id=execution_id,
            command=data["command"],
            params=data.get("params", {}),
            timeout_sec=data.get("timeout_sec", agent_settings.default_bot_timeout_sec),
        )
        cancel_event = asyncio.Event()
        self.cancellation_events[execution_id] = cancel_event

        async def worker() -> None:
            self.busy = True
            self.current_execution_id = execution_id
            logger.info("run_job %s: %s", execution_id, spec.command)
            try:
                result = await run_job(
                    spec,
                    on_log=lambda source, message: self.send_job_log(
                        execution_id, "INFO", source, message
                    ),
                    workdir=agent_settings.bots_workdir,
                    cancellation_event=cancel_event,
                )
                await self.send_job_result(
                    result.execution_id, result.status, result.exit_code,
                    result.duration_sec, result.error_summary,
                )
                logger.info("job_result %s: %s (%.1fs)",
                            result.execution_id, result.status, result.duration_sec)
            finally:
                self.busy = False
                self.current_execution_id = None
                self.cancellation_events.pop(execution_id, None)

        asyncio.create_task(worker())

    async def handle_cancel_job(self, data: dict) -> None:
        execution_id = data["execution_id"]
        event = self.cancellation_events.get(execution_id)
        if event:
            event.set()
            logger.info("cancel_job recibido para %s", execution_id)
        else:
            await self.send_job_log(
                execution_id, "WARN", "system", "No hay ejecución activa con ese id"
            )

    # ------------------------------------------------------------------
    # Bucle principal
    # ------------------------------------------------------------------

    async def heartbeat_loop(self) -> None:
        while self.running:
            if self.ws is not None:
                try:
                    await self.send_heartbeat()
                except Exception as exc:  # noqa: BLE001
                    logger.warning("heartbeat falló: %s", exc)
            await asyncio.sleep(agent_settings.heartbeat_interval_sec)

    async def listen(self) -> None:
        """Bucle receptor: procesa mensajes del Control Room."""
        assert self.ws is not None
        async for raw in self.ws:
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                logger.warning("JSON inválido recibido: %.100s", raw)
                continue

            msg_type = data.get("type")
            if msg_type == "run_job":
                await self.handle_run_job(data)
            elif msg_type == "cancel_job":
                await self.handle_cancel_job(data)
            elif msg_type == "ack":
                logger.debug("ack: %.100s", data)
            elif msg_type == "ping":
                await self.send({
                    "type": "ack", "agent_id": self.agent_id, "timestamp": now_iso(),
                })
            else:
                logger.debug("mensaje no manejado: %s", msg_type)

    async def connect_forever(self) -> None:
        """Conecta y reconecta con backoff exponencial (MVP-06 lo pulirá)."""
        backoff = agent_settings.reconnect_initial_backoff_sec
        max_backoff = agent_settings.reconnect_max_backoff_sec

        while self.running:
            try:
                logger.info("Conectando a %s ...", self.ws_url)
                async with websockets.connect(self.ws_url) as ws:
                    self.ws = ws
                    backoff = agent_settings.reconnect_initial_backoff_sec  # reset
                    await self.send_register()
                    hb_task = asyncio.create_task(self.heartbeat_loop())
                    try:
                        await self.listen()
                    except websockets.ConnectionClosed as exc:
                        logger.warning("Conexión cerrada: %s", exc)
                    finally:
                        hb_task.cancel()
            except (OSError, websockets.InvalidURI, websockets.InvalidHandshake) as exc:
                logger.warning("No se pudo conectar: %s", exc)

            self.ws = None
            if not self.running:
                break
            logger.info("Reintentando en %.1fs ...", backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, max_backoff)


def main() -> None:
    agent = BotAgent()
    logger.info("Bot Agent iniciado (agent_id=%s)", agent.agent_id)
    try:
        asyncio.run(agent.connect_forever())
    except KeyboardInterrupt:
        agent.running = False
        logger.info("Bot Agent detenido por el usuario")
        sys.exit(0)


if __name__ == "__main__":
    main()