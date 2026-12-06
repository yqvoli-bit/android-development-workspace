"""FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend.app.core.config import FRONTEND_DIR, settings
from backend.app.core.lan_guard import lan_pin_guard
from backend.app.routes import (
    academy,
    agents,
    ai,
    backup,
    chat,
    conversations,
    documents,
    health,
    images,
    memories,
)
from backend.app.services.agents.approval_gate import init_agent_log_table
from backend.app.services.memory.database import init_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_database()
    init_agent_log_table()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    lifespan=lifespan
)
app.middleware("http")(lan_pin_guard)
app.include_router(health.router)
app.include_router(chat.router)
app.include_router(ai.router)
app.include_router(conversations.router)
app.include_router(memories.router)
app.include_router(documents.router)
app.include_router(academy.router)
app.include_router(agents.router)
app.include_router(backup.router)
app.include_router(images.router)
# Serve the frontend from the same origin.
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
