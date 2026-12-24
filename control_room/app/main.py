"""Control Room — FastAPI aplicación.

Endpoints REST:
  GET  /health          - estado del servicio
  GET  /agents          - listar agentes conectados
  GET  /bots            - listar bots del catálogo
  GET  /executions      - listar ejecuciones

WebSocket:
  WS  /ws/agent         - canal bidireccional con Bot Agents
"""

import asyncio
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session, create_engine, select

from .config import settings
from .models import (
    Agent,
    AgentStatus,
    Bot,
    Execution,
    ExecutionStatus,
    SQLModel,
)
from .schemas import (
    AgentRegister,
    AgentResponse,
    BotCreate,
    BotResponse,
    ExecutionCreate,
    ExecutionResponse,
    HealthResponse,
    WSRegister,
    WSHeartbeat,
    WSJobLog,
    WSJobResult,
    WSRunJob,
    WSCancelJob,
)

# ---------------------------------------------------------------------------
# Base de datos
# ---------------------------------------------------------------------------

engine = create_engine(settings.database_url, echo=False)


def init_db() -> None:
    """Crea todas las tablas definidas en los modelos SQLModel."""
    SQLModel.metadata.create_all(engine)


def get_session() -> Session:
    with Session(engine) as session:
        yield session


# ---------------------------------------------------------------------------
# Gestor de conexiones WebSocket activas
# ---------------------------------------------------------------------------

class ConnectionManager:
    """Almacena las conexiones WebSocket activas por agent_id.

    Nota: el accept() se hace UNA sola vez en el endpoint; aquí solo
    registramos la conexión ya aceptada.
    """

    def __init__(self) -> None:
        self.active: Dict[str, WebSocket] = {}

    def register(self, agent_id: str, websocket: WebSocket) -> None:
        self.active[agent_id] = websocket

    def disconnect(self, agent_id: str) -> None:
        self.active.pop(agent_id, None)

    async def send_personal(self, agent_id: str, message: dict[str, Any]) -> None:
        websocket = self.active.get(agent_id)
        if websocket:
            await websocket.send_text(json.dumps(message, default=str))

    async def broadcast(self, message: dict[str, Any]) -> None:
        payload = json.dumps(message, default=str)
        for websocket in list(self.active.values()):
            await websocket.send_text(payload)

    def is_connected(self, agent_id: str) -> bool:
        return agent_id in self.active


manager = ConnectionManager()


# ---------------------------------------------------------------------------
# Aplicación FastAPI
# ---------------------------------------------------------------------------

app = FastAPI(title="Mini Control Room", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


# Crear tablas al importar el módulo (necesario para TestClient y pruebas rápidas)
init_db()


# ---------------------------------------------------------------------------
# Endpoints REST
# ---------------------------------------------------------------------------

@app.get("/health", response_model=HealthResponse, tags=["health"])
def health() -> HealthResponse:
    """Estado del servicio."""
    return HealthResponse()


@app.get("/agents", response_model=List[AgentResponse], tags=["agents"])
def list_agents(session: Session = Depends(get_session)) -> List[AgentResponse]:
    """Lista todos los agentes registrados."""
    agents = session.exec(select(Agent)).all()
    return [AgentResponse.model_validate(a, from_attributes=True) for a in agents]


@app.post("/agents", response_model=AgentResponse, tags=["agents"])
def register_agent(
    payload: AgentRegister, session: Session = Depends(get_session)
) -> AgentResponse:
    """Registra un nuevo agente (llamado por el Bot Agent al conectarse)."""
    agent = Agent(
        name=payload.name,
        api_key_hash="",  # MVP: se llena en fase de autenticación real
        hostname=payload.hostname,
        os=payload.os,
        version=payload.version,
        tags=",".join(payload.tags),
        status=AgentStatus.ONLINE,
        last_heartbeat_at=datetime.now(timezone.utc),
    )
    session.add(agent)
    session.commit()
    session.refresh(agent)
    return AgentResponse.model_validate(agent, from_attributes=True)


@app.get("/bots", response_model=List[BotResponse], tags=["bots"])
def list_bots(session: Session = Depends(get_session)) -> List[BotResponse]:
    """Lista todos los bots del catálogo."""
    bots = session.exec(select(Bot)).all()
    return [BotResponse.model_validate(b, from_attributes=True) for b in bots]


@app.post("/bots", response_model=BotResponse, tags=["bots"])
def create_bot(payload: BotCreate, session: Session = Depends(get_session)) -> BotResponse:
    """Crea un nuevo bot en el catálogo."""
    bot = Bot(
        name=payload.name,
        version=payload.version,
        entrypoint=payload.entrypoint,
        default_timeout_sec=payload.default_timeout_sec,
        is_active=payload.is_active,
    )
    session.add(bot)
    session.commit()
    session.refresh(bot)
    return BotResponse.model_validate(bot, from_attributes=True)


@app.get("/executions", response_model=List[ExecutionResponse], tags=["executions"])
def list_executions(session: Session = Depends(get_session)) -> List[ExecutionResponse]:
    """Lista todas las ejecuciones registradas."""
    executions = session.exec(select(Execution)).all()
    return [ExecutionResponse.model_validate(e, from_attributes=True) for e in executions]


@app.post("/executions", response_model=ExecutionResponse, tags=["executions"])
def create_execution(
    payload: ExecutionCreate, session: Session = Depends(get_session)
) -> ExecutionResponse:
    """Crea una nueva ejecución (disparo manual de bot)."""
    execution = Execution(
        bot_id=payload.bot_id,
        agent_id=payload.agent_id,
        status=ExecutionStatus.PENDING,
        params_json=json.dumps(payload.params, default=str),
    )
    session.add(execution)
    session.commit()
    session.refresh(execution)
    return ExecutionResponse.model_validate(execution, from_attributes=True)


# ---------------------------------------------------------------------------
# WebSocket — canal con Bot Agents
# ---------------------------------------------------------------------------

@app.websocket("/ws/agent")
async def websocket_agent(websocket: WebSocket) -> None:
    """Endpoint WebSocket para comunicación con Bot Agents.

    Mensajes del agente → Control Room:
      register, heartbeat, job_log, job_result

    Mensajes del Control Room → agente:
      run_job, cancel_job, ping, ack
    """
    agent_id: Optional[str] = None

    try:
        await websocket.accept()

        while True:
            raw = await websocket.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_text(
                    json.dumps({"error": "invalid_json", "detail": "Cuerpo JSON inválido"})
                )
                continue

            msg_type = data.get("type")

            if msg_type == "register":
                register = WSRegister(**data)
                agent_id = register.agent_id
                manager.register(agent_id, websocket)
                # Echo de confirmación
                await manager.send_personal(
                    agent_id,
                    {"type": "ack", "agent_id": agent_id, "timestamp": datetime.now(timezone.utc).isoformat()},
                )

            elif msg_type == "heartbeat":
                heartbeat = WSHeartbeat(**data)
                agent_id = heartbeat.agent_id
                if agent_id not in manager.active:
                    manager.register(agent_id, websocket)

            elif msg_type == "job_log":
                log = WSJobLog(**data)
                agent_id = log.agent_id
                # MVP: aquí se persistiría en execution_logs
                await manager.send_personal(
                    agent_id,
                    {"type": "ack", "agent_id": agent_id, "timestamp": datetime.now(timezone.utc).isoformat()},
                )

            elif msg_type == "job_result":
                result = WSJobResult(**data)
                agent_id = result.agent_id
                # MVP: aquí se cerraría la ejecución y se dispararían alertas si falló
                await manager.send_personal(
                    agent_id,
                    {"type": "ack", "agent_id": agent_id, "timestamp": datetime.now(timezone.utc).isoformat()},
                )

            elif msg_type == "ping":
                ping = WSPing(**data)
                await manager.send_personal(
                    ping.agent_id,
                    {"type": "ack", "agent_id": ping.agent_id, "timestamp": datetime.now(timezone.utc).isoformat()},
                )

            else:
                await websocket.send_text(
                    json.dumps({"error": "unknown_type", "detail": f"Tipo de mensaje no reconocido: {msg_type}"})
                )

    except WebSocketDisconnect:
        if agent_id:
            manager.disconnect(agent_id)
    except Exception as exc:  # noqa: BLE001
        await websocket.send_text(json.dumps({"error": "internal", "detail": str(exc)}))
        if agent_id:
            manager.disconnect(agent_id)