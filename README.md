# Mini Control Room — MVP (mini-A360 / SAM v2)

> **Objetivo:** MVP funcional en 3 semanas que replique el núcleo conceptual de Automation Anywhere: una sala de control central (Control Room) que orquesta y audita bots ejecutados por agentes livianos (Bot Agent) en cada VM.

---

## Arquitectura

```mermaid
flowchart LR
  UI["Panel Web / API Docs"] --> CR["Control Room (FastAPI)"]
  CR <--> DB["Base de datos (SQLite / PostgreSQL)"]
  CR --> ALERT["Alertas (Webhook Telegram / Email)"]
  AG1["Bot Agent VM 1"] <-->|"WebSocket TLS (wss://)"| CR
  AG2["Bot Agent VM 2"] <-->|"WebSocket TLS (wss://)"| CR
  AG1 --> BOT1["Subproceso Bot A"]
  AG2 --> BOT2["Subproceso Bot B"]
```

**Decisión clave de red:** El **Bot Agent** siempre inicia la conexión *saliente* hacia el Control Room (`wss://`). No hace falta abrir puertos entrantes en las VMs.

---

## Stack mínimo

| Capa | Tecnología | Por qué |
|------|------------|---------|
| Control Room | Python 3.11+, FastAPI, uvicorn | REST + WebSockets nativos, OpenAPI automático |
| Base de datos | PostgreSQL (prod) / SQLite (dev) + SQLModel | ORM + Pydantic unificados, migración fácil |
| Tiempo real | WebSockets (`websockets` lib) | Canal bidireccional persistente |
| Bot Agent | Python 3.11+, `subprocess`, `psutil` | Cross-platform, control de timeouts/procesos |
| Ejecución bots | `venv` aislado o CLI | Aislamiento de dependencias |
| Secretos | `pydantic-settings`, JWT/API Key por agente | Sin credenciales en código |
| Observabilidad | JSON logs (`structlog`), `httpx` webhook | Trazabilidad por `execution_id`, alertas inmediatas |
| Empaquetado | Docker + Docker Compose, GitHub Actions | Un comando levanta todo, CI básico |

---

## Estructura del proyecto

```
mini-control-room/
  control_room/
    app/
      main.py              # FastAPI + rutas REST y endpoint WebSocket
      models.py            # Tablas y modelos SQLModel
      schemas.py           # Validación Pydantic de contratos JSON
      scheduler.py         # Monitor de heartbeats caídos y cola pendiente
      alerts.py            # Envío de webhook (Telegram/Teams/email)
      security.py          # Validación de API Key / tokens de agente
    Dockerfile
  bot_agent/
    agent.py               # Cliente WebSocket con reconexión exponencial
    runner.py              # Subprocesos aislados, timeout y captura de logs
    config.py              # Variables de entorno y credenciales
  bots_demo/
    hello_bot/main.py      # Bot exitoso de prueba
    fail_bot/main.py       # Bot que falla/tarda para demostrar timeout y alertas
  tests/
    test_api.py            # Pruebas básicas de endpoints y estados
  docker-compose.yml       # Levanta Control Room + PostgreSQL
  README.md                # Este archivo
```

---

## Contrato WebSocket (resumen)

Todos los mensajes: `type`, `timestamp` (ISO-8601 UTC), `agent_id`.

**Agent → Control Room:** `register`, `heartbeat` (cada 15s), `job_log`, `job_result`
**Control Room → Agent:** `run_job`, `cancel_job`, `ping`/`ack`

Ejemplo `run_job`:
```json
{
  "type": "run_job",
  "execution_id": "exec-20261220-001",
  "bot_name": "conciliacion_diaria",
  "version": "1.0.0",
  "command": ["python", "bots/conciliacion_diaria/main.py"],
  "params": { "fecha": "2026-12-20" },
  "timeout_sec": 300,
  "max_retries": 2
}
```

---

## Modelo de datos (tablas clave)

- `agents` — inventario y estado de cada VM
- `bots` — catálogo versionado de bots
- `executions` — auditoría completa de cada corrida
- `execution_logs` — trazabilidad cronológica (stdout/stderr/system)
- `audit_events` — registro inmutable de acciones (quién lanzó qué)
- `alerts` — historial de incidentes notificados

---

## Cómo levantar (desarrollo)

Este proyecto usa **uv** como gestor de paquetes de Python.

```bash
# 1. Copia .env.example a .env y ajusta valores
cp .env.example .env

# 2. Levanta Control Room (FastAPI + SQLite)
uv run uvicorn control_room.app.main:app --reload --port 8000

# 3. Prueba el endpoint de salud
curl http://localhost:8000/health

# 4. En otra terminal, levanta Bot Agent (cuando exista agent.py - MVP-03)
uv run python -m bot_agent.agent
```

Endpoints disponibles (MVP-02):

| Método | Ruta | Descripción |
|--------|------|-------------|
| GET | `/health` | Estado del servicio |
| GET | `/agents` | Listar agentes registrados |
| POST | `/agents` | Registrar un agente |
| GET | `/bots` | Listar catálogo de bots |
| POST | `/bots` | Crear un bot |
| GET | `/executions` | Listar ejecuciones |
| POST | `/executions` | Crear una ejecución |
| WS | `/ws/agent` | Canal WebSocket con Bot Agents |

Documentación automática: http://localhost:8000/docs (Swagger/OpenAPI)

### Bot Agent (en otra terminal)

```bash
# Conecta al Control Room (ws://localhost:8000/ws/agent por defecto)
# Cada 15s envía heartbeat (estado + CPU/RAM vía psutil)
uv run python -m bot_agent.agent
```

Al recibir `run_job`, ejecuta el bot en un subproceso aislado con timeout,
transmite `job_log` (stdout/stderr línea a línea) y cierra con `job_result`
(`SUCCEEDED` / `FAILED` / `TIMEOUT` / `CANCELLED`). Si pierde la conexión,
reintenta con backoff exponencial.

### Bots de demostración

| Bot | Comportamiento | Uso en la demo |
|-----|----------------|----------------|
| `bots_demo/hello_bot` | Procesa y termina con exit 0 | Corrida exitosa |
| `bots_demo/fail_bot` | `{"modo": "fail"}` falla con exit 1; `{"modo": "timeout"}` cuelga | Fallo con alerta / timeout |

---

## Roadmap (3 semanas)

| Semana | Entregables |
|--------|-------------|
| 1 | Conectividad y ejecución básica (MVP-01 a MVP-03) |
| 2 | Resiliencia, auditoría, alertas (MVP-04 a MVP-06) |
| 3 | Empaquetado, tests, demo (MVP-07, MVP-08) |

Ver plan completo en [`plan_mvp_control_room_bot_agent.md`](plan_mvp_control_room_bot_agent.md).

---

## Decisiones de arquitectura (defensa en entrevistas)

1. **¿Por qué el agente abre el WebSocket hacia el Control Room?**  
   Salida iniciada por el agente = sin puertos entrantes, atraviesa NAT/firewall corporativo, escala a cientos de VMs sin reconfigurar red.

2. **¿Qué pasa si el agente pierde red 20s durante una ejecución?**  
   Heartbeat cada 15s → a los 45s sin heartbeat el Control Room marca `OFFLINE`. La ejecución en curso sigue corriendo localmente; al recuperar conexión, el agente reenvía `job_result` y logs bufferizados.

3. **¿Idempotencia / no duplicar procesos?**  
   `execution_id` (correlation ID) único por disparo. El Control Room no reenvía `run_job` si ya hay uno `BUSY` para ese bot en ese agente. El bot debe ser idempotente por diseño (reprocesar misma fecha = sobrescribir, no duplicar).

4. **Auditoría SOX**  
   - `audit_events`: quién (user/api_key), qué (`RUN_JOB`/`CANCEL`), parámetros, resultado.  
   - `execution_logs`: stdout/stderr línea a línea con timestamp.  
   - Secretos: API Key por agente (hash en BD), JWT rotativo, `.env` fuera de git, futura integración Vault.

5. **¿De 5 a 200 VMs?**  
   - Cola dedicada (Redis/RabbitMQ) entre Control Room y agentes.  
   - Múltiples réplicas de Control Room detrás de load balancer.  
   - Bot Agent reescrito en Go → binario único sin dependencias.  
   - PostgreSQL con connection pooling (PgBouncer) + read replicas.

---

## Licencia

MIT — Portfolio técnico educativo. No es un producto comercial.