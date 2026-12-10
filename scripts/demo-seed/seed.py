#!/usr/bin/env python3
"""Create deterministic demo accounts, events and subscribers.

Safety: destructive changes are limited to the three exact demo email addresses
below. Two explicit environment confirmations are required before any write.
"""
import hashlib
import hmac
import os
import secrets
import sys
from datetime import datetime
from urllib.parse import urlparse

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://event_platform:changeme@localhost:5432/event_platform",
)
REQUIRED_CONFIRM = "I_UNDERSTAND_THIS_IS_NOT_PRODUCTION"
DEMO_ACCOUNTS = [
    {"name": "Анна Смирнова", "email": "demo.anna@example.test", "password": "DemoAnna2027!"},
    {"name": "Дмитрий Волков", "email": "demo.dmitry@example.test", "password": "DemoDmitry2027!"},
    {"name": "Елена Морозова", "email": "demo.elena@example.test", "password": "DemoElena2027!"},
]
DEMO_EMAILS = [a["email"] for a in DEMO_ACCOUNTS]
PBKDF2_ITERATIONS = 200_000

EVENTS = [
    {
        "owner": "demo.anna@example.test",
        "title": "Основы Python: первый проект за вечер",
        "description": "Практический вводный интенсив по Python. Разберём переменные, условия, циклы и создадим небольшую программу.",
        "raw_text": "Демо-мероприятие. Вводный практический интенсив по Python.",
        "date": "2027-02-10 18:30:00", "duration_minutes": 120,
        "location_raw": "Онлайн, ссылка после регистрации", "location_resolved": "Онлайн",
        "is_online": True, "price_amount": 0, "price_currency": "RUB",
        "price_for_members": None,
    },
    {
        "owner": "demo.anna@example.test",
        "title": "Нейросети в работе: практические сценарии",
        "description": "Разберём применение генеративных нейросетей для поиска идей, работы с текстом и автоматизации повседневных задач.",
        "raw_text": "Демо-мероприятие. Практикум по использованию нейросетей.",
        "date": "2027-02-18 19:00:00", "duration_minutes": 90,
        "location_raw": "Москва, ул. Тверская, 7", "location_resolved": "Москва, ул. Тверская, 7",
        "is_online": False, "price_amount": 1500, "price_currency": "RUB",
        "price_for_members": 1200,
    },
    {
        "owner": "demo.elena@example.test",
        "title": "UX/UI: от идеи до первого макета",
        "description": "Знакомство с пользовательскими сценариями, структурой интерфейса и основами визуального проектирования.",
        "raw_text": "Демо-мероприятие. Воркшоп по UX/UI-дизайну.",
        "date": "2027-03-03 17:00:00", "duration_minutes": 150,
        "location_raw": "Онлайн, платформа видеоконференций", "location_resolved": "Онлайн",
        "is_online": True, "price_amount": 900, "price_currency": "RUB",
        "price_for_members": None,
    },
    {
        "owner": "demo.dmitry@example.test",
        "title": "Продвижение личного бренда",
        "description": "Практическая встреча о позиционировании, контент-плане и развитии профессионального присутствия.",
        "raw_text": "Демо-мероприятие. Встреча по личному бренду.",
        "date": "2027-03-12 18:00:00", "duration_minutes": 120,
        "location_raw": "Санкт-Петербург, Невский проспект, 28",
        "location_resolved": "Санкт-Петербург, Невский проспект, 28",
        "is_online": False, "price_amount": 2000, "price_currency": "RUB",
        "price_for_members": 1700,
    },
    {
        "owner": "demo.elena@example.test",
        "title": "Мастер-класс по Figma",
        "description": "Создадим экран приложения, поработаем с компонентами, сетками и базовыми интерактивными прототипами.",
        "raw_text": "Демо-мероприятие. Практический мастер-класс по Figma.",
        "date": "2027-03-20 12:00:00", "duration_minutes": 180,
        "location_raw": "Онлайн, ссылка после регистрации", "location_resolved": "Онлайн",
        "is_online": True, "price_amount": 500, "price_currency": "RUB",
        "price_for_members": None,
    },
    {
        "owner": "demo.dmitry@example.test",
        "title": "Как запустить свой проект: от гипотезы к плану",
        "description": "Обсудим проверку идеи, целевую аудиторию, минимальный продукт и первые шаги запуска.",
        "raw_text": "Демо-мероприятие. Семинар о запуске собственного проекта.",
        "date": "2027-04-02 16:00:00", "duration_minutes": 120,
        "location_raw": "Казань, ул. Баумана, 15", "location_resolved": "Казань, ул. Баумана, 15",
        "is_online": False, "price_amount": 1200, "price_currency": "RUB",
        "price_for_members": 1000,
    },
]

SUBSCRIBERS = [
    ("Иван Петров", "ivan.petrov@example.test"), ("Мария Соколова", "maria.sokolova@example.test"),
    ("Алексей Орлов", "alex.orlov@example.test"), ("Ольга Кузнецова", "olga.k@example.test"),
    ("Максим Волков", "max.volkov@example.test"), ("Дарья Смирнова", "daria.s@example.test"),
    ("Никита Фёдоров", "nikita.f@example.test"), ("Полина Васильева", "polina.v@example.test"),
    ("Артём Михайлов", "artem.m@example.test"), ("Екатерина Новикова", "ekaterina.n@example.test"),
    ("Кирилл Павлов", "kirill.p@example.test"), ("София Морозова", "sofia.m@example.test"),
    ("Роман Егоров", "roman.e@example.test"), ("Алина Попова", "alina.p@example.test"),
    ("Михаил Лебедев", "mikhail.l@example.test"), ("Виктория Козлова", "v.kozlova@example.test"),
    ("Денис Семёнов", "denis.s@example.test"), ("Ксения Павлова", "ksenia.p@example.test"),
    ("Егор Андреев", "egor.a@example.test"), ("Анастасия Белова", "anastasia.b@example.test"),
    ("Тимур Захаров", "timur.z@example.test"), ("Вероника Громова", "veronika.g@example.test"),
    ("Павел Власов", "pavel.v@example.test"), ("Лилия Фомина", "lilia.f@example.test"),
]

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS
    )
    return f"pbkdf2_sha256${salt}${digest.hex()}"

def check_safety():
    if os.getenv("DEMO_SEED_ALLOW") != "1":
        raise SystemExit("Отказ: установите DEMO_SEED_ALLOW=1 для разрешения записи.")
    if os.getenv("DEMO_SEED_CONFIRM") != REQUIRED_CONFIRM:
        raise SystemExit(
            "Отказ: для подтверждения тестовой БД установите "
            f"DEMO_SEED_CONFIRM={REQUIRED_CONFIRM}"
        )
    url = make_url(DATABASE_URL)
    host = (url.host or "").lower()
    if host not in {"localhost", "127.0.0.1", "::1", "db"}:
        raise SystemExit(f"Отказ: недопустимый DB host: {host!r}. Разрешены localhost/127.0.0.1/db.")
    if url.database != "event_platform":
        raise SystemExit(f"Отказ: ожидается БД event_platform, получено {url.database!r}.")
    if os.getenv("APP_ENV", "").lower() in {"prod", "production"}:
        raise SystemExit("Отказ: APP_ENV указывает на production.")

def main():
    check_safety()
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args={"connect_timeout": 5})
    try:
        with engine.begin() as conn:
            conn.execute(text("""
                DELETE FROM experts
                WHERE email IN (:e1, :e2, :e3)
            """), {"e1": DEMO_EMAILS[0], "e2": DEMO_EMAILS[1], "e3": DEMO_EMAILS[2]})

            expert_ids = {}
            for account in DEMO_ACCOUNTS:
                result = conn.execute(text("""
                    INSERT INTO experts (name, email, password_hash, bio)
                    VALUES (:name, :email, :password_hash, :bio)
                    RETURNING id
                """), {
                    "name": account["name"],
                    "email": account["email"],
                    "password_hash": hash_password(account["password"]),
                    "bio": "Демо-профиль эксперта event-platform.",
                })
                expert_ids[account["email"]] = result.scalar_one()

            event_ids = []
            for event in EVENTS:
                params = dict(event)
                owner = params.pop("owner")
                params["expert_id"] = expert_ids[owner]
                result = conn.execute(text("""
                    INSERT INTO events (
                        expert_id, title, description, raw_text, date,
                        duration_minutes, location_raw, location_resolved,
                        is_online, price_amount, price_currency,
                        price_for_members, status
                    ) VALUES (
                        :expert_id, :title, :description, :raw_text,
                        CAST(:date AS TIMESTAMP), :duration_minutes,
                        :location_raw, :location_resolved, :is_online,
                        :price_amount, :price_currency, :price_for_members, 'draft'
                    )
                    RETURNING id
                """), params)
                event_ids.append(result.scalar_one())

            # Four registrations per event; addresses are unique per event.
            for index, event_id in enumerate(event_ids):
                for offset in range(4):
                    name, email = SUBSCRIBERS[(index * 4 + offset) % len(SUBSCRIBERS)]
                    conn.execute(text("""
                        INSERT INTO subscribers (event_id, name, email)
                        VALUES (:event_id, :name, :email)
                        ON CONFLICT (event_id, email) DO NOTHING
                    """), {"event_id": event_id, "name": name, "email": email})

        print("Демо-данные созданы.")
        print(f"Эксперты: {len(DEMO_ACCOUNTS)}; мероприятия: {len(EVENTS)}; регистрации: {len(EVENTS) * 4}.")
        print("Пароли тестовых аккаунтов:")
        for account in DEMO_ACCOUNTS:
            print(f"  {account['email']}  /  {account['password']}")
    finally:
        engine.dispose()

if __name__ == "__main__":
    main()
