import asyncio
import json
import queue
import threading
from datetime import datetime, timezone
from http import HTTPStatus
from json import JSONDecodeError
from typing import Any, AsyncIterator, NoReturn

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import HTMLResponse, StreamingResponse

router = APIRouter()
MAX_PAYLOAD_BYTES = 1_048_576
MAX_PENDING_EVENTS = 100
_SUBSCRIBERS: set[queue.Queue[str]] = set()
_SUBSCRIBERS_LOCK = threading.Lock()

INCOMING_POSTS_PAGE = """<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Mensajes recibidos | SoftRestaurant</title>
  <style>
    body { font: 16px system-ui, sans-serif; margin: 2rem auto; max-width: 62rem; padding: 0 1rem; color: #172b4d; background: #f5f7fa; }
    main { background: white; border: 1px solid #d5dce5; border-radius: 10px; padding: 1.5rem; }
    header { align-items: center; display: flex; flex-wrap: wrap; gap: 1rem; justify-content: space-between; }
    button { background: #174a7e; border: 0; border-radius: 5px; color: white; cursor: pointer; font: inherit; padding: .6rem 1rem; }
    button:disabled { cursor: wait; opacity: .6; }
    article { border-top: 1px solid #d5dce5; margin-top: 1.25rem; padding-top: 1rem; }
    article h2 { font-size: 1rem; margin-bottom: .25rem; }
    .meta { color: #53657d; font-size: .9rem; }
    pre { background: #f5f7fa; border-radius: 5px; overflow-x: auto; padding: 1rem; white-space: pre-wrap; overflow-wrap: anywhere; }
    #message { min-height: 1.5rem; }
  </style>
</head>
<body>
  <main>
    <header>
      <div>
        <h1>Mensajes recibidos</h1>
        <p>Ventas JSON recibidas desde SoftRestaurant ERP.</p>
        <p>URL receptora: <code>POST /api/v1/integrations/softrestaurant</code></p>
        <p>Esta página muestra en vivo los mensajes recibidos; no se guardan.</p>
      </div>
    </header>
    <p id="message" role="status" aria-live="polite"></p>
    <section id="posts" aria-live="polite"></section>
  </main>
  <script>
    const message = document.getElementById("message");
    const posts = document.getElementById("posts");
    const stream = new EventSource("/api/v1/integrations/softrestaurant/stream");

    stream.onopen = () => {
      message.textContent = "Conectado en vivo; esperando mensajes.";
    };
    stream.onmessage = (event) => {
      let incoming;
      try {
        incoming = JSON.parse(event.data);
      } catch {
        message.textContent = "No fue posible mostrar un mensaje recibido.";
        return;
      }
      const article = document.createElement("article");
      const heading = document.createElement("h2");
      heading.textContent = `Mensaje recibido · ${incoming.received_at}`;
      const payload = document.createElement("pre");
      payload.textContent = JSON.stringify(incoming.payload, null, 2);
      article.append(heading, payload);
      posts.prepend(article);
      while (posts.children.length > 50) posts.lastElementChild.remove();
      message.textContent = "Mensaje recibido en vivo.";
    };
    stream.onerror = () => {
      message.textContent = "Conexión interrumpida; intentando reconectar…";
    };
  </script>
</body>
</html>
"""


def _reject_json_constant(value: str) -> NoReturn:
    raise ValueError(f"{value} is not valid JSON")


def _broadcast_incoming_post(payload: Any, received_at: str) -> None:
    event = json.dumps(
        {"received_at": received_at, "payload": payload},
        ensure_ascii=False,
        separators=(",", ":"),
    )
    with _SUBSCRIBERS_LOCK:
        subscribers = tuple(_SUBSCRIBERS)
    for subscriber in subscribers:
        try:
            subscriber.put_nowait(event)
        except queue.Full:
            try:
                subscriber.get_nowait()
            except queue.Empty:
                pass
            try:
                subscriber.put_nowait(event)
            except queue.Full:
                pass


async def _incoming_post_events(request: Request) -> AsyncIterator[str]:
    subscriber: queue.Queue[str] = queue.Queue(maxsize=MAX_PENDING_EVENTS)
    with _SUBSCRIBERS_LOCK:
        _SUBSCRIBERS.add(subscriber)
    try:
        yield ": connected\n\n"
        while not await request.is_disconnected():
            try:
                event = await asyncio.to_thread(subscriber.get, True, 15)
            except queue.Empty:
                yield ": keep-alive\n\n"
            else:
                yield f"data: {event}\n\n"
    finally:
        with _SUBSCRIBERS_LOCK:
            _SUBSCRIBERS.discard(subscriber)


@router.get(
    "/integration/incoming",
    response_class=HTMLResponse,
    include_in_schema=False,
)
def incoming_posts_page() -> HTMLResponse:
    return HTMLResponse(INCOMING_POSTS_PAGE)


@router.post(
    "/api/v1/integrations/softrestaurant",
    tags=["integrations"],
    summary="Receive and stream a SoftRestaurant ERP sales post",
)
async def receive_softrestaurant_post(request: Request) -> dict[str, str]:
    content_type = (
        request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    )
    if content_type != "application/json" and not content_type.endswith("+json"):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Content-Type must be application/json",
        )

    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            declared_size = int(content_length)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Content-Length must be a non-negative integer",
            ) from exc
        if declared_size < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Content-Length must be a non-negative integer",
            )
        if declared_size > MAX_PAYLOAD_BYTES:
            raise HTTPException(
                status_code=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                detail=f"JSON payload must not exceed {MAX_PAYLOAD_BYTES} bytes",
            )

    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_PAYLOAD_BYTES:
            raise HTTPException(
                status_code=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                detail=f"JSON payload must not exceed {MAX_PAYLOAD_BYTES} bytes",
            )

    try:
        raw_payload = body.decode("utf-8")
        payload = json.loads(raw_payload, parse_constant=_reject_json_constant)
    except (UnicodeDecodeError, JSONDecodeError, RecursionError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Request body must contain valid UTF-8 JSON",
        ) from exc

    received_at = datetime.now(timezone.utc).isoformat()
    _broadcast_incoming_post(payload, received_at)
    return {"received_at": received_at, "status": "received"}


@router.get(
    "/api/v1/integrations/softrestaurant/stream",
    tags=["integrations"],
    summary="Stream incoming SoftRestaurant ERP sales posts",
)
async def stream_softrestaurant_posts(request: Request) -> StreamingResponse:
    return StreamingResponse(
        _incoming_post_events(request),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
