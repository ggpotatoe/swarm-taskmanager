"""Task manager REST API (FastAPI + PostgreSQL).

Runs as a stateless Swarm service: every replica talks to the same
PostgreSQL service, reached by its service name (default: "db").
"""
import os
import socket
import time
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, HTTPException
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

HOSTNAME = socket.gethostname()  # container ID -> shows which replica answered


def read_secret(env_file_var: str, env_var: str, default: str = "") -> str:
    """Read a value from a Docker secret file (preferred) or an env var."""
    path = os.getenv(env_file_var)
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    return os.getenv(env_var, default)


DB_HOST = os.getenv("DB_HOST", "db")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "tasks")
DB_USER = os.getenv("DB_USER", "tasks")
DB_PASSWORD = read_secret("DB_PASSWORD_FILE", "DB_PASSWORD")

CONNINFO = (
    f"host={DB_HOST} port={DB_PORT} dbname={DB_NAME} "
    f"user={DB_USER} password={DB_PASSWORD} connect_timeout=5"
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id          SERIAL PRIMARY KEY,
    title       VARCHAR(200) NOT NULL,
    done        BOOLEAN      NOT NULL DEFAULT FALSE,
    created_by  VARCHAR(100) NOT NULL,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);
"""

pool: Optional[ConnectionPool] = None


def init_db(retries: int = 30, delay: float = 2.0) -> None:
    """Wait for the database (it may start after the API) and create the schema."""
    for attempt in range(1, retries + 1):
        try:
            with pool.connection() as conn:
                conn.execute(SCHEMA)
            print(f"[{HOSTNAME}] database ready (attempt {attempt})", flush=True)
            return
        except Exception as exc:  # noqa: BLE001
            print(f"[{HOSTNAME}] waiting for database ({attempt}/{retries}): {exc}", flush=True)
            time.sleep(delay)
    raise RuntimeError("database not reachable")


@asynccontextmanager
async def lifespan(_: FastAPI):
    global pool
    pool = ConnectionPool(CONNINFO, min_size=1, max_size=5, open=False,
                          kwargs={"row_factory": dict_row})
    pool.open(wait=False)
    init_db()
    yield
    pool.close()


app = FastAPI(title="Swarm Task Manager API", version="1.0.0", lifespan=lifespan,
              root_path="/api")


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class TaskPatch(BaseModel):
    done: bool


class Task(BaseModel):
    id: int
    title: str
    done: bool
    created_by: str
    created_at: datetime


@app.get("/health")
def health():
    """Liveness + DB connectivity check (used by the Docker healthcheck)."""
    try:
        with pool.connection() as conn:
            conn.execute("SELECT 1")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"db unavailable: {exc}") from exc
    return {"status": "ok", "replica": HOSTNAME}


@app.get("/info")
def info():
    return {"replica": HOSTNAME, "version": app.version}


@app.get("/tasks", response_model=list[Task])
def list_tasks():
    with pool.connection() as conn:
        return conn.execute("SELECT * FROM tasks ORDER BY id DESC").fetchall()


@app.post("/tasks", response_model=Task, status_code=201)
def create_task(task: TaskIn):
    with pool.connection() as conn:
        return conn.execute(
            "INSERT INTO tasks (title, created_by) VALUES (%s, %s) RETURNING *",
            (task.title.strip(), HOSTNAME),
        ).fetchone()


@app.patch("/tasks/{task_id}", response_model=Task)
def update_task(task_id: int, patch: TaskPatch):
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE tasks SET done = %s WHERE id = %s RETURNING *",
            (patch.done, task_id),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="task not found")
    return row


@app.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int):
    with pool.connection() as conn:
        cur = conn.execute("DELETE FROM tasks WHERE id = %s", (task_id,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="task not found")
