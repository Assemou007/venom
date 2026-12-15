"""Interface web locale (FastAPI)."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from venom import __version__
from venom.config import Config, load_config
from venom.events import EventBus
from venom.llm.base import LLMError
from venom.runtime import build_runtime

logger = logging.getLogger("venom.server")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    session: str = Field(default="web", max_length=64)


class ChatResponse(BaseModel):
    answer: str


def create_app(
    cfg: Config | None = None,
    events: EventBus | None = None,
    voice: bool = False,
) -> FastAPI:
    cfg = cfg or load_config()
    events = events or EventBus()
    runtime = build_runtime(cfg)
    static_dir = Path(__file__).parent / "static"
    idle_detail = (
        "Dis « Hey Venom »"
        if voice
        else "Mode texte — lance « venom hud » pour la voix"
    )
    events.state("idle", idle_detail)

    async def warmup() -> None:
        try:
            await asyncio.to_thread(runtime.agent.warmup)
        except LLMError as exc:
            logger.warning("Préchauffage du modèle impossible : %s", exc)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        task = asyncio.create_task(warmup())
        app.state.warmup_task = task
        yield
        task.cancel()

    app = FastAPI(title="Venom", version=__version__, lifespan=lifespan)
    app.state.runtime = runtime
    app.state.events = events
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/api/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "version": __version__,
            "model": cfg.llm.model,
            "provider": cfg.llm.provider,
            "wake_engine": cfg.voice.wake_engine,
            "voice": voice,
            "facts": len(runtime.store.all_facts(limit=500)),
        }

    @app.post("/api/chat", response_model=ChatResponse)
    async def chat(request: ChatRequest) -> ChatResponse:
        events.state("thinking", "Réflexion…")
        try:
            answer = await asyncio.to_thread(
                runtime.agent.run,
                request.message,
                request.session,
                lambda _question: False,
                None,
            )
        except LLMError as exc:
            events.state("error", str(exc))
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        events.state("idle", idle_detail)
        return ChatResponse(answer=answer)

    @app.websocket("/api/events")
    async def stream(websocket: WebSocket) -> None:
        await websocket.accept()
        token, queue = events.subscribe(asyncio.get_running_loop())

        async def pump() -> None:
            for event in events.snapshot():
                await websocket.send_json(event)
            while True:
                await websocket.send_json(await queue.get())

        sender = asyncio.create_task(pump())
        try:
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            sender.cancel()
            events.unsubscribe(token)

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(static_dir / "index.html")

    return app
