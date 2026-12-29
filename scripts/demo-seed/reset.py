#!/usr/bin/env python3
"""Remove only the known demo experts; related events and registrations cascade."""
import os
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://event_platform:changeme@localhost:5432/event_platform",
)
CONFIRM = "I_UNDERSTAND_THIS_IS_NOT_PRODUCTION"
DEMO_EMAILS = (
    "demo.anna@example.test",
    "demo.dmitry@example.test",
    "demo.elena@example.test",
)

def main():
    if os.getenv("DEMO_SEED_ALLOW") != "1" or os.getenv("DEMO_SEED_CONFIRM") != CONFIRM:
        raise SystemExit(
            "Отказ: перед сбросом задайте DEMO_SEED_ALLOW=1 и "
            f"DEMO_SEED_CONFIRM={CONFIRM}"
        )
    url = make_url(DATABASE_URL)
    if (url.host or "").lower() not in {"localhost", "127.0.0.1", "::1", "db"}:
        raise SystemExit(f"Отказ: недопустимый DB host {url.host!r}.")
    if url.database != "event_platform":
        raise SystemExit(f"Отказ: ожидается БД event_platform, получено {url.database!r}.")
    if os.getenv("APP_ENV", "").lower() in {"prod", "production"}:
        raise SystemExit("Отказ: APP_ENV указывает на production.")

    engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args={"connect_timeout": 5})
    try:
        with engine.begin() as conn:
            result = conn.execute(text("""
                DELETE FROM experts
                WHERE email IN (:e1, :e2, :e3)
            """), {"e1": DEMO_EMAILS[0], "e2": DEMO_EMAILS[1], "e3": DEMO_EMAILS[2]})
            print(f"Удалено демо-аккаунтов: {result.rowcount}.")
            print("Связанные мероприятия, страницы, публикации и регистрации удалены каскадно.")
    finally:
        engine.dispose()

if __name__ == "__main__":
    main()
