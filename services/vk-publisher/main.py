from publication_guard import authorize
from datetime import datetime, timezone
import asyncio
import json
import logging
import os
import re
import time
import uuid

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import httpx
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("uvicorn.error")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://event_platform:changeme@db:5432/event_platform",
)
PUBLIC_SITE_URL = os.getenv(
    "PUBLIC_SITE_URL", "http://localhost:8010").rstrip("/")
VK_API_VERSION = os.getenv("VK_API_VERSION", "5.199")
VK_TIMEOUT = float(os.getenv("VK_TIMEOUT", "20.0"))
VK_MAX_RETRIES = int(os.getenv("VK_MAX_RETRIES", "1"))

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://ollama:11434").rstrip("/")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:1.5b")
LLM_CONNECT_TIMEOUT = float(os.getenv("LLM_CONNECT_TIMEOUT", "5.0"))
LLM_READ_TIMEOUT = float(os.getenv("LLM_READ_TIMEOUT", "60.0"))
LLM_OVERALL_TIMEOUT = float(os.getenv("LLM_OVERALL_TIMEOUT", "70.0"))
LLM_MAX_RETRIES = int(os.getenv("LLM_MAX_RETRIES", "1"))
LLM_ENABLED = os.getenv("VK_LLM_ENABLED", "1") == "1"

connect_args = {"connect_timeout": 5} if DATABASE_URL.startswith(
    "postgresql") else {}
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    pool_timeout=10,
    connect_args=connect_args,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


app = FastAPI(title="vk-publisher")
Instrumentator(excluded_handlers=["/metrics", "/health"]).instrument(app).expose(
    app, include_in_schema=False
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:8010",
        "http://localhost:8020",
        "http://localhost:8080",
        "http://site:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(_request: Request, exc: SQLAlchemyError):
    logger.error("vk_publisher_db_unavailable error=%s", type(exc).__name__)
    return JSONResponse(
        status_code=503,
        content={
            "detail": "База данных временно недоступна. Повторите попытку позже.",
            "retryable": True,
        },
        headers={"Retry-After": "5"},
    )


class PublishRequest(BaseModel):
    event_id: str
    approved: bool = Field(default=False, strict=True)
    request_id: uuid.UUID | None = None


def resolve_vk_credentials(event_row: dict) -> tuple[str, str] | None:
    if os.getenv("VK_DRY_RUN", "0") == "1":
        return None
    group_id = (event_row.get("vk_group_id")
                or os.getenv("VK_GROUP_ID", "")).strip()
    token = (event_row.get("vk_access_token")
             or os.getenv("VK_ACCESS_TOKEN", "")).strip()
    if not (group_id and token):
        return None
    clean_group_id = group_id.lstrip("-")
    return clean_group_id, token


def _build_header(event: dict) -> list[str]:
    lines = [f"🔥 {event['title']}"]
    if event.get("date"):
        dt = event["date"]
        formatted_dt = dt.strftime("%d.%m.%Y в %H:%M") if hasattr(
            dt, "strftime") else str(dt)
        lines.append(f"📅 Когда: {formatted_dt}")
    location = event.get("location_resolved") or event.get("location_raw")
    if location:
        lines.append(f"📍 Где: {location}")
    elif event.get("is_online"):
        lines.append("📍 Формат: Онлайн")
    price = event.get("price_amount")
    if price is not None:
        price_val = float(price)
        price_str = (
            "Бесплатно"
            if price_val == 0
            else f"{int(price_val) if price_val.is_integer() else price_val} ₽"
        )
        lines.append(f"💳 Стоимость: {price_str}")
    return lines


def _build_footer(event: dict) -> list[str]:
    lines: list[str] = []
    if event.get("expert_name"):
        lines.append(f"Ведущий: {event['expert_name']}")
    lines.append(f"👉 Записаться: {PUBLIC_SITE_URL}/event/{event['id']}")
    return lines


def format_vk_post(event: dict, description: str | None = None) -> str:
    lines = _build_header(event)

    body = (description or "").strip()
    if not body:
        body = (event.get("description")
                or event.get("raw_text") or "").strip()

    if body:
        lines.append("")
        lines.append(body)

    footer = _build_footer(event)
    if footer:
        lines.append("")
        lines.extend(footer)
    return "\n".join(lines)


LLM_SYSTEM_PROMPT = (
    "Ты — SMM-редактор. На вход даёшь JSON с данными мероприятия. "
    "Сгенерируй ТОЛЬКО текст описания поста для ВК: 2–4 коротких абзаца, "
    "живой дружелюбный тон, без эмодзи, без markdown, без заголовков, "
    "без дат, цен, адресов и ссылок (их добавит система). "
    "Не выдумывай факты, которых нет во входных данных. "
    "Пиши по-русски. Верни только текст описания."
)

_FORBIDDEN_IN_LLM_BODY = re.compile(r"https?://|₽|\bруб\b", re.IGNORECASE)

llm_lock = asyncio.Lock()


def _llm_input(event: dict) -> dict:
    return {
        "title": event.get("title"),
        "description": (event.get("description") or event.get("raw_text") or "")[:1200],
        "is_online": bool(event.get("is_online")),
        "expert_name": event.get("expert_name"),
    }


async def _generate_description_with_llm(event: dict) -> str | None:
    if not LLM_ENABLED:
        return None

    payload = {
        "model": LLM_MODEL,
        "stream": False,
        "options": {"temperature": 0.7, "num_predict": 300},
        "messages": [
            {"role": "system", "content": LLM_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": json.dumps(_llm_input(event), ensure_ascii=False),
            },
        ],
    }

    try:
        async with asyncio.timeout(LLM_OVERALL_TIMEOUT):
            async with llm_lock:
                last_exc: Exception | None = None
                for attempt in range(LLM_MAX_RETRIES + 1):
                    try:
                        async with httpx.AsyncClient(
                            timeout=httpx.Timeout(
                                LLM_READ_TIMEOUT, connect=LLM_CONNECT_TIMEOUT),
                            trust_env=False,
                        ) as client:
                            resp = await client.post(f"{OLLAMA_URL}/api/chat", json=payload)
                            resp.raise_for_status()
                            envelope = resp.json()
                        if envelope.get("done") is not True or envelope.get("done_reason") != "stop":
                            raise ValueError("incomplete llm response")
                        content = envelope["message"]["content"]
                        if not isinstance(content, str):
                            raise ValueError("non-string llm content")
                        text = content.strip()
                        if len(text) < 20:
                            raise ValueError("llm returned too short text")
                        if _FORBIDDEN_IN_LLM_BODY.search(text):
                            raise ValueError(
                                "llm inserted forbidden static elements")
                        return text
                    except (
                        httpx.ConnectError,
                        httpx.ReadTimeout,
                        httpx.RemoteProtocolError,
                        httpx.HTTPStatusError,
                        ValueError,
                        KeyError,
                        TypeError,
                    ) as exc:
                        last_exc = exc
                        is_retryable = (
                            not isinstance(exc, httpx.HTTPStatusError)
                            or exc.response.status_code >= 500
                        )
                        if attempt < LLM_MAX_RETRIES and is_retryable:
                            logger.warning(
                                "vk_llm_retry attempt=%s error=%s",
                                attempt + 1,
                                type(exc).__name__,
                            )
                            await asyncio.sleep(0.5 * (attempt + 1))
                            continue
                        raise
                if last_exc is not None:
                    raise last_exc
    except Exception as exc:
        logger.warning("vk_llm_fallback error=%s", type(exc).__name__)
        return None


class VKRejected(RuntimeError):
    """VK explicitly rejected the request; this differs from an unknown outcome."""


def publish_to_vk_api(group_id: str, access_token: str, message: str) -> str:
    # Never blindly retry wall.post after a read timeout: the post may exist.
    response = httpx.post(
        "https://api.vk.com/method/wall.post",
        data={"owner_id": f"-{group_id}", "from_group": 1, "message": message,
              "access_token": access_token, "v": VK_API_VERSION},
        timeout=httpx.Timeout(VK_TIMEOUT, connect=5.0),
    )
    response.raise_for_status()
    payload = response.json()
    if "error" in payload:
        error = payload["error"]
        raise VKRejected(f"VK API error {error.get('error_code', '?')}: {error.get('error_msg', 'Request rejected')}")
    post_id = payload.get("response", {}).get("post_id")
    if not post_id:
        raise RuntimeError("VK API не вернул post_id: результат требует проверки")
    return f"https://vk.com/wall-{group_id}_{post_id}"


def operation_id(event_id, request_id):
    return uuid.uuid5(uuid.NAMESPACE_URL, f"event-platform:vk:{event_id}:{request_id}")


def publication_result(row, event_id, request_id):
    status = row["status"]
    url = row.get("external_url")
    messages = {
        "processing": "Публикация выполняется. Проверяем результат, не отправляя пост повторно.",
        "published": ("Тестовый режим: пост сформирован, реальный ВК не вызывался." if url and "wall-mock_" in url else f"Пост опубликован в ВК: {url}" if url else "Пост опубликован в ВК"),
        "failed": "ВК отклонил публикацию. Проверьте подключение сообщества и права токена.",
        "unknown": "ВК не подтвердил результат. Проверьте стену сообщества перед повторной публикацией.",
    }
    at = row.get("published_at")
    return {"status": status, "publication_id": str(row["id"]), "event_id": str(event_id),
            "request_id": str(request_id), "channel": "vk", "external_url": url,
            "published_at": at.isoformat() if hasattr(at, "isoformat") else at,
            "message": messages.get(status, "Статус публикации требует проверки")}


def find_operation(db, pub_id):
    return db.execute(text("SELECT id, status, external_url, published_at FROM publications WHERE id = :id AND channel = 'vk'"),
                      {"id": str(pub_id)}).mappings().first()


@app.get("/publications/{event_id}/{request_id}")
def publication_status(event_id: str, request_id: uuid.UUID, request: Request, db: Session = Depends(get_db)):
    # Read-only status still requires a valid JWT and event ownership.
    authorize(event_id, True, request.headers.get("Authorization", ""), db)
    row = find_operation(db, operation_id(uuid.UUID(event_id), request_id))
    if row is None:
        raise HTTPException(404, "Операция публикации не найдена")
    return JSONResponse(publication_result(row, event_id, request_id), headers={"Cache-Control": "no-store"})


@app.post("/publish")
async def publish(req: PublishRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    authorize(req.event_id, req.approved, request.headers.get("Authorization", ""), db)
    event_uuid = uuid.UUID(req.event_id)
    request_id = req.request_id or uuid.uuid4()
    pub_id = operation_id(event_uuid, request_id)
    # authorize holds the event row lock, serializing concurrent claims of this key.
    existing = find_operation(db, pub_id)
    if existing is not None:
        code = {"published": 200, "processing": 202, "unknown": 409, "failed": 502}.get(existing["status"], 409)
        return JSONResponse(publication_result(existing, event_uuid, request_id), status_code=code)
    row = db.execute(text("""
        SELECT e.id, e.title, e.description, e.raw_text, e.date,
               e.location_raw, e.location_resolved, e.is_online, e.price_amount, e.status,
               ex.name AS expert_name, ex.vk_group_id, ex.vk_access_token
        FROM events e LEFT JOIN experts ex ON ex.id = e.expert_id WHERE e.id = :event_id
    """), {"event_id": str(event_uuid)}).mappings().first()
    if row is None:
        raise HTTPException(404, "Мероприятие не найдено")
    event = dict(row)
    db.execute(text("""INSERT INTO publications (id, event_id, channel, status)
        VALUES (:id, :event_id, 'vk', 'processing')"""), {"id": str(pub_id), "event_id": str(event_uuid)})
    db.commit()  # Durable operation BEFORE LLM/VK; release the event lock while waiting.
    description = await _generate_description_with_llm(event)
    text_source = "llm" if description else "template"
    post_text = format_vk_post(event, description=description)
    credentials = resolve_vk_credentials(event)
    mode = "vk_api" if credentials else "mock"
    url, error, status = None, None, "published"
    if credentials:
        try:
            url = await asyncio.to_thread(publish_to_vk_api, *credentials, post_text)
        except VKRejected as exc:
            status, error = "failed", str(exc)
        except Exception as exc:
            status, error = "unknown", type(exc).__name__
            logger.warning("vk_result_unknown event_id=%s operation_id=%s error=%s", event_uuid, pub_id, error)
    else:
        url = f"https://vk.com/wall-mock_{str(event_uuid)[:8]}_{str(pub_id)[:6]}"
        logger.info("vk_mock event_id=%s operation_id=%s text_source=%s", event_uuid, pub_id, text_source)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    stored = {"id": pub_id, "status": status, "external_url": url,
              "published_at": now if status == "published" else None}
    result = publication_result(stored, event_uuid, request_id)
    result.update(mode=mode, text_source=text_source, post_text=post_text, persisted=True)
    try:
        db.execute(text("""UPDATE publications SET status=:status, external_url=:url,
            error_message=:error, published_at=:at WHERE id=:id"""),
            {"status": status, "url": url, "error": error, "at": stored["published_at"], "id": str(pub_id)})
        if status == "published":
            db.execute(text("UPDATE events SET status='published', updated_at=:at WHERE id=:id"),
                       {"at": now, "id": str(event_uuid)})
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception("vk_status_save_failed event_id=%s operation_id=%s", event_uuid, pub_id)
        if status == "published":
            # The external effect is known. Do not turn a successful post into a false failure.
            result.update(persisted=False, message=f"Пост опубликован: {url}. Статус в кабинете не сохранён; не публикуйте повторно.")
            return result
        raise HTTPException(503, "Статус операции не сохранён. Проверьте ВК перед повтором.") from None
    if status != "published":
        return JSONResponse(result, status_code=409 if status == "unknown" else 502)
    return result


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "vk-publisher"}


@app.get("/ready")
def ready():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok", "service": "vk-publisher", "db": "ok"}
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"status": "degraded",
                     "service": "vk-publisher", "db": "unavailable"},
            headers={"Retry-After": "5"},
        )
