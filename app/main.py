"""FastAPI application: serves the chat UI and the /chat API."""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import STATIC_DIR, TEMPLATES_DIR, get_api_key, get_model
from .errors import ChatError
from .llm import generate_reply
from .schemas import ChatRequest, ChatResponse

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("support_assistant")

app = FastAPI(title="Enterprise AI Customer Support Assistant", version="1.0.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def _error(status: int, code: str, message: str, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": message, "code": code}, headers=headers)


@app.exception_handler(ChatError)
async def chat_error_handler(_: Request, exc: ChatError) -> JSONResponse:
    return _error(exc.status_code, exc.code, exc.message, exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    first = exc.errors()[0] if exc.errors() else {}
    message = str(first.get("msg", "Invalid request.")).removeprefix("Value error, ")
    loc = first.get("loc", ())
    if "message" in loc and first.get("type") == "missing":
        message = "Message cannot be empty. Type your question and try again."
    return _error(400, "invalid_request", message)


@app.exception_handler(Exception)
async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error: %s", exc)
    return _error(500, "internal_error", "Something went wrong on the server. Please try again.")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(TEMPLATES_DIR / "index.html")


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "api_key_configured": get_api_key() is not None,
        "model": get_model(),
    }


@app.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest) -> ChatResponse:
    # Sync endpoint: FastAPI runs it in a worker thread, so the blocking Groq
    # call never stalls the event loop.
    reply, model = generate_reply(payload.message, payload.history)
    return ChatResponse(reply=reply, model=model)
