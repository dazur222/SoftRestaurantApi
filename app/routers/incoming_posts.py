import json
from http import HTTPStatus
from json import JSONDecodeError
from typing import Any, NoReturn

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse

from ..repositories.incoming_posts import list_incoming_posts, save_incoming_post

router = APIRouter()
MAX_PAYLOAD_BYTES = 1_048_576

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
        <p>Los mensajes se archivan para consulta; esta página no procesa ventas.</p>
      </div>
      <button id="refresh" type="button">Actualizar</button>
    </header>
    <p id="message" role="status" aria-live="polite"></p>
    <section id="posts" aria-live="polite"></section>
  </main>
  <script>
    const message = document.getElementById("message");
    const posts = document.getElementById("posts");
    const refresh = document.getElementById("refresh");

    async function loadPosts() {
      refresh.disabled = true;
      message.textContent = "Cargando mensajes…";
      try {
        const response = await fetch("/api/v1/integrations/softrestaurant?limit=50");
        if (!response.ok) throw new Error("No fue posible cargar los mensajes.");
        const data = await response.json();
        posts.replaceChildren();
        for (const post of data.items) {
          const article = document.createElement("article");
          const heading = document.createElement("h2");
          heading.textContent = `Mensaje #${post.id}`;
          const meta = document.createElement("p");
          meta.className = "meta";
          meta.textContent = `${post.received_at} · ${post.content_type}`;
          const payload = document.createElement("pre");
          payload.textContent = JSON.stringify(post.payload, null, 2);
          article.append(heading, meta, payload);
          posts.append(article);
        }
        message.textContent = data.total
          ? `${data.total} mensaje(s) recibido(s). Se muestran los más recientes.`
          : "Todavía no se han recibido mensajes.";
      } catch (error) {
        message.textContent = error.message;
      } finally {
        refresh.disabled = false;
      }
    }

    refresh.addEventListener("click", loadPosts);
    loadPosts();
    window.setInterval(loadPosts, 10000);
  </script>
</body>
</html>
"""


def _reject_json_constant(value: str) -> NoReturn:
    raise ValueError(f"{value} is not valid JSON")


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
    summary="Receive and archive a SoftRestaurant ERP sales post",
)
async def receive_softrestaurant_post(request: Request) -> dict[str, int | str]:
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
        json.loads(raw_payload, parse_constant=_reject_json_constant)
    except (UnicodeDecodeError, JSONDecodeError, RecursionError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Request body must contain valid UTF-8 JSON",
        ) from exc

    saved_post = save_incoming_post(raw_payload, content_type)
    return {**saved_post, "status": "received"}


@router.get(
    "/api/v1/integrations/softrestaurant",
    tags=["integrations"],
    summary="List received SoftRestaurant posts",
)
def get_softrestaurant_posts(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    return list_incoming_posts(limit, offset)
