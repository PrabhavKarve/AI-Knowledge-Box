import asyncio
import json
import logging
import time
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from openai import (APIConnectionError, APITimeoutError, AuthenticationError,
                    OpenAIError, PermissionDeniedError, RateLimitError)
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as HTTPError

from . import ai
from .content import extract_page
from .search import Library, splitter

root = Path(__file__).resolve().parents[1]
load_dotenv(root / ".env")
app = FastAPI(title="Folio Knowledge Inbox")
library = Library(root / "data")
log = logging.getLogger("folio")
log.setLevel(logging.INFO)
log.addHandler(logging.StreamHandler())


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Source(Input):
    type: Literal["note", "url"]
    content: str = Field(min_length=1, max_length=50000)
    title: str = Field(default="", max_length=160)


class Question(Input):
    question: str = Field(min_length=1, max_length=1000)


def error(status, code, message):
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


@app.middleware("http")
async def record(request, call_next):
    start = time.monotonic()
    try:
        response = await call_next(request)
    except Exception as exc:
        log.error(json.dumps(dict(event="exception", kind=type(exc).__name__)))
        response = error(500, "internal", "Unexpected server error.")
    log.info(json.dumps(dict(method=request.method, path=request.url.path, status=response.status_code,
                             elapsed_ms=round((time.monotonic()-start)*1000))))
    return response


@app.exception_handler(HTTPError)
async def http_error(request, exc):
    return error(exc.status_code, f"http_{exc.status_code}", exc.detail)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    detail = exc.errors()[0]
    return error(422, "validation", f"{detail['loc'][-1]} — {detail['msg']}")


@app.exception_handler(OpenAIError)
async def upstream(request, exc):
    log.warning(json.dumps(dict(event="provider_error", kind=type(exc).__name__)))
    if isinstance(exc, AuthenticationError):
        return error(502, "authentication", "OpenAI rejected the API key. Check OPENAI_API_KEY in .env and restart the backend.")
    if isinstance(exc, PermissionDeniedError):
        return error(502, "permission", "OpenAI denied access. Check the project and model permissions.")
    if isinstance(exc, APITimeoutError):
        return error(504, "timeout", "OpenAI timed out. Please retry.")
    if isinstance(exc, APIConnectionError):
        return error(502, "connection", "Cannot reach OpenAI. Check the server network, proxy and TLS settings.")
    if isinstance(exc, RateLimitError):
        return error(429, "rate_limit", "OpenAI limit reached. Check quota or retry later.")
    return error(502, "provider", "OpenAI request failed. Check credentials and connectivity.")


@app.post("/ingest", status_code=201)
async def ingest(source: Source, defer_index: bool = False):
    content = await extract_page(source.content) if source.type == "url" else source.content
    if not content:
        raise HTTPException(422, "No readable text found.")
    if len(content) > 200000:
        raise HTTPException(413, "Article exceeds 200,000 characters.")
    item = await persist(library.save, source, content)
    if defer_index:
        return item
    try:
        return await index_item(item["id"])
    except (OpenAIError, HTTPException) as exc:
        log.warning(json.dumps(dict(event="index_pending", kind=type(exc).__name__)))
        return item


@app.post("/items/{item_id}/index")
async def index_item(item_id: str):
    item = library.items.get(item_id)
    if not item:
        raise HTTPException(404, "Item not found.")
    if item["chunks"]:
        return item
    parts = await asyncio.to_thread(splitter.split_text, item["content"])
    vectors = []
    for start in range(0, len(parts), 64):
        vectors.extend(await ai.embed(parts[start:start + 64]))
    return await persist(library.attach, item, parts, vectors)


async def persist(fn, *args):
    try:
        return await asyncio.to_thread(fn, *args)
    except OSError as exc:
        log.error(json.dumps(dict(event="storage_error", kind=type(exc).__name__)))
        raise HTTPException(503, "Could not save locally. Check disk space and permissions.") from exc


@app.get("/items")
async def items():
    return list(reversed(library.items.values()))


@app.post("/query")
async def query(payload: Question):
    fallback = dict(answer="I couldn’t find enough evidence in your saved items.", sources=[])
    if not library.items:
        return fallback
    if not any(item["chunks"] for item in library.items.values()):
        return dict(answer="Your items are saved but still need indexing. Open an item to retry.", sources=[])
    vector, = await ai.embed([payload.question])
    hits = library.retrieve(payload.question, vector)
    if not hits:
        return fallback
    result = await ai.generate(payload.question, hits)
    if not result or not result.sources or any(i < 1 or i > len(hits) for i in result.sources):
        return fallback
    return dict(answer=result.answer, sources=[hits[i-1] for i in dict.fromkeys(result.sources)])


@app.get("/", include_in_schema=False)
async def home():
    return FileResponse(root / "frontend/index.html")


app.mount("/assets", StaticFiles(directory=root / "frontend/dist", check_dir=False))
