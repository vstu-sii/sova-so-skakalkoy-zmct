# Demo seed для event-platform

Скрипты создают в PostgreSQL тестовые аккаунты экспертов, мероприятия и регистрации.

## Что создаётся

- 3 тестовых эксперта;
- 6 мероприятий со статусом `draft`;
- 24 регистрации подписчиков;
- пароли хешируются тем же способом, что и в extractor: PBKDF2-HMAC-SHA256, 200 000 итераций, формат `pbkdf2_sha256$salt$hash`.

Все адреса используют зарезервированный домен `example.test`. Реальные VK- и SMTP-данные не добавляются. Записи в `pages` и `publications` не создаются.

## Тестовые аккаунты

| Эксперт | Email | Пароль |
|---|---|---|
| Анна Смирнова | `demo.anna@example.test` | `DemoAnna2027!` |
| Дмитрий Волков | `demo.dmitry@example.test` | `DemoDmitry2027!` |
| Елена Морозова | `demo.elena@example.test` | `DemoElena2027!` |

## Требования

Python 3.10+ и доступ к PostgreSQL. Установить зависимости:

```bash
python -m pip install "SQLAlchemy>=2.0,<3" "psycopg2-binary>=2.9,<3"
```

В `database.py` приложения значение по умолчанию:
`postgresql://event_platform:changeme@localhost:5432/event_platform`.

В `compose.dev.yml` сервис PostgreSQL публикует порт `${POSTGRES_PORT:-5432}`. Если используются другие параметры из `.env`, укажите соответствующий `DATABASE_URL` вручную.

## Запуск

Из корня репозитория запустите dev-БД:

```bash
docker compose -f compose.dev.yml up -d db
```

Linux/macOS/Git Bash:

```bash
export DATABASE_URL="postgresql://event_platform:changeme@localhost:5432/event_platform"
export DEMO_SEED_ALLOW=1
export DEMO_SEED_CONFIRM=I_UNDERSTAND_THIS_IS_NOT_PRODUCTION
bash scripts/demo-seed/seed.sh
```

Windows PowerShell:

```powershell
$env:DATABASE_URL = "postgresql://event_platform:changeme@localhost:5432/event_platform"
$env:DEMO_SEED_ALLOW = "1"
$env:DEMO_SEED_CONFIRM = "I_UNDERSTAND_THIS_IS_NOT_PRODUCTION"
python scripts/demo-seed/seed.py
```

Повторный запуск `seed.py` пересоздаёт только перечисленные ниже демо-аккаунты и их связанные данные, поэтому набор остаётся детерминированным.

## Сброс

Linux/macOS/Git Bash:

```bash
python scripts/demo-seed/reset.py
```

Windows PowerShell:

```powershell
python scripts/demo-seed/reset.py
```

Для сброса должны быть заданы те же `DATABASE_URL`, `DEMO_SEED_ALLOW` и `DEMO_SEED_CONFIRM`. Скрипт удаляет только три точных email:
- `demo.anna@example.test`
- `demo.dmitry@example.test`
- `demo.elena@example.test`

Схема использует `ON DELETE CASCADE` от `experts` к `events`, а от `events` — к `pages`, `publications` и `subscribers`. Остальные аккаунты и данные не затрагиваются.

## Защита от случайного запуска

Оба Python-скрипта отказываются работать без двух явных переменных подтверждения. Дополнительно разрешены только DB host `localhost`, `127.0.0.1`, `::1` или `db`, имя БД `event_platform`; при `APP_ENV=prod`/`production` запуск блокируется.

Это дополнительная защита, а не гарантия определения production: перед запуском обязательно проверьте `DATABASE_URL` и убедитесь, что он указывает на локальную dev-БД. Не запускайте скрипты на Demo Day против production. Скрипты не вызывают `docker compose down -v`, не удаляют volumes и не очищают таблицы целиком.

## Проверка Delivery Lab 6

В CI `Delivery API, faults and PostgreSQL seed` используется отдельная
PostgreSQL 16. Проверено: два seed подряд дают 3 экспертов / 6 событий /
24 регистрации без дубликатов; password_hash принимается настоящим auth;
reset каскадно убирает демо-события и участников, но сохраняет контрольного
не-демо эксперта. Результат — docs/demo/artifacts/delivery-ci/api-and-seed.xml.

Повторный seed меняет UUID и поэтому ссылки на демо-события: набор
детерминирован по содержимому и количеству, а не по ID. Не пересоздавать
его после того, как ссылки уже внесены в презентацию.

Для безопасной репетиции публикации даже при глобально настроенных
VK_GROUP_ID/VK_ACCESS_TOKEN включить VK_DRY_RUN=1 у publisher. Отсутствие
токенов в demo-профиле само по себе не отключает глобальные credentials.
Реальную публикацию и рассылку seed не выполняет.
