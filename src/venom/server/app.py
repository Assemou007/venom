"""Interface web locale (FastAPI)."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from venom import __version__
from venom.config import load_config
from venom.llm.base import LLMError
from venom.runtime import build_runtime

logger = logging.getLogger("venom.server")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    session: str = Field(default="web", max_length=64)


class ChatResponse(BaseModel):
    answer: str


def create_app() -> FastAPI:
    cfg = load_config()
    runtime = build_runtime(cfg)
    static_dir = Path(__file__).parent / "static"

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

    @app.get("/api/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "version": __version__,
            "model": cfg.llm.model,
            "provider": cfg.llm.provider,
            "facts": len(runtime.store.all_facts(limit=500)),
        }

    @app.post("/api/chat", response_model=ChatResponse)
    async def chat(request: ChatRequest) -> ChatResponse:
        try:
            answer = await asyncio.to_thread(
                runtime.agent.run,
                request.message,
                request.session,
                lambda _question: False,
                None,
            )
        except LLMError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return ChatResponse(answer=answer)

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(static_dir / "index.html")

    return app
