"""FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend.app.core.config import FRONTEND_DIR, settings
from backend.app.routes import ai, chat, health, conversations, memories, documents, academy
from backend.app.services.memory.database import init_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_database()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    lifespan=lifespan
)
app.include_router(health.router)
app.include_router(chat.router)
app.include_router(ai.router)
app.include_router(conversations.router)
app.include_router(memories.router)
app.include_router(documents.router)
app.include_router(academy.router)
# Serve the frontend from the same origin.
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
