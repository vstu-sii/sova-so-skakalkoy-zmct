# Протокол развёртывания по README — `uborochka-xd8j` (Lab 7)

- **Репозиторий:** `https://github.com/vstu-sii/uborochka-xd8j`
- **Ветка по умолчанию при клоне:** `main` (`0aa66ff`, также проверен тег `final` `85c7d55`)
- **Дата проверки:** 2026-12-29
- **Среда:** Windows 11, Python 3.13.17, Docker Compose v5.1.3 (чистое окружение в `venv` + валидация Compose-конфига; на хосте также заранее занят порт `5432` локальным PostgreSQL)

## Итог проверки

Развернуться строго по шагам из `README.md` на ветке `main` без правок и ручных обходов **не получилось** по Docker-пути (требуются запущенный Docker daemon, свободный порт `5432`, флаг `-d` и ручной запуск миграций). При этом сам сервис на `main` (`src/main.py`) в чистом Python-окружении установился и поднялся до рабочего `/health` за **19.77 с** (укладывается в лимит `< 10 минут`), но оказался Hello-World-заглушкой лабы 3, а актуальная рабочая версия проекта лежит в теге `final`, который не влит в `main`.

## Пошаговый протокол и найденные затыки

| Шаг по README | Что делали | Результат / ошибка | Где проблема |
|---|---|---|---|
| 1. Клонирование | `git clone https://github.com/vstu-sii/uborochka-xd8j.git` | На Windows со стандартным `schannel` оборвалось: `error: RPC failed; curl 56 schannel: server closed abruptly (missing close_notify)` / `fatal: early EOF`. Сработало с `-c http.sslBackend=openssl --depth 1` | Особенность TLS/сети на Windows; по умолчанию клонируется ветка `main` (`0aa66ff`), а не `final` (`85c7d55`) |
| 2. Настройка `.env` | `cp .env.example .env` (`README.md:26-27`) | `README.md:27` требует заполнить `.env` реальными `TELEGRAM_BOT_TOKEN` и `AI_API_KEY`, но приложение на `main` (`src/main.py`) вообще не читает эти переменные (на `final` вообще используется `GIGACHAT_AUTH_KEY`, а не `AI_API_KEY`) | `README.md:27`, `.env.example:1-8` |
| 3. Проверка и запуск Compose | `docker compose -f docker-compose.dev.yml config --quiet` → затем `docker compose -f docker-compose.dev.yml up -d --build` (`README.md:28`) | Синтаксис Compose валиден (`exit 0`). При запуске: (1) на тестовой машине Docker Desktop daemon не поднялся (`failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine`, `0.53 с`); (2) на хосте порт `5432` уже занят локальным PostgreSQL (`TCP 0.0.0.0:5432 LISTENING PID 4616`), а в `docker-compose.dev.yml:50` порт захардкожен `"5432:5432"` без `${POSTGRES_PORT:-5432}`; (3) в `README.md:28` команда дана без `-d` (блокирует терминал) | `README.md:28`, `docker-compose.dev.yml:49-50` |
| 4. Миграции БД | Проверка применения `database/migrations/0001_init.sql` | Сервис `migrate` в `docker-compose.dev.yml:61-77` спрятан в `profiles: ["tools"]` и при `up --build` не запускается. В комментарии `docker-compose.dev.yml:60` указана неверная команда со старым именем файла (`compose.dev.yml` вместо `docker-compose.dev.yml`). В `README.md` шаг миграций не описан | `docker-compose.dev.yml:60-63`, `README.md:21-35` |
| 5. Альтернативный чистый старт (Python `venv`) | Создано чистое `python -m venv`, выполнено `pip install -r requirements.txt` и `uvicorn src.main:app --host 127.0.0.1 --port 18080` | Установка зависимостей: **`18.81 с`** (`exit 0`). Подъём `uvicorn` до ответа `/health`: **`0.96 с`**. Эндпоинты ответили: `GET /` → `200` (`"Hello world in prod — фундамент готов..."`), `GET /health` → `200` (`{"status":"healthy"}`), `POST /webhook/telegram` → `200` (`{"status":"received"}`). Линтеры `ruff check src` и `black --check src` — без ошибок | `src/main.py:19-42` (на `main` всё ещё заглушка вместо основного кода из `final`) |
| 6. Запуск тестов `pytest` | `pytest -q` в том же `venv` после `pip install -r requirements.txt` | Упало до старта тестов: `ModuleNotFoundError: No module named 'urllib3'` — в `pytest.ini:7` прописан фильтр `ignore::urllib3.exceptions.InsecureRequestWarning`, а `urllib3` ставится только через `tests/evals/requirements.txt`. После доустановки `pip install -r tests/evals/requirements.txt` прошло **`76 passed in 8.94s`** | `pytest.ini:6-7`, `requirements.txt`, `README.md` (нет команды запуска тестов) |
| 7. Проверка прод-URL из README | `GET https://uborochka-xd8j.onrender.com/health` (`README.md:17`) | Получен ответ `HTTP 429 Too Many Requests` (ограничение хостинга Render на момент проверки 29.12.2026) | `README.md:17` |

## Замер времени

- Установка зависимостей в чистый `venv`: **18.81 с**
- Старт приложения до ответа `/health`: **0.96 с**
- **Итого до рабочего API без Docker:** **19.77 с** (< 10 минут по нормативу `README.md:34`)
- Прохождение тестов (`pytest -q` после доустановки `tests/evals/requirements.txt`): **8.94 с** (76 passed)

## Что исправлено в PR

Правки в `README.md` (предупреждение о портах `8000`/`5432` и необязательности реальных ключей для заглушки, флаг `-d`, `down`, верная команда миграций с `docker-compose.dev.yml`, установка `tests/evals/requirements.txt` для `pytest`, пометка про тег `final`) подготовлены в ветке `fix/readme-deploy-check` — подробности и ссылка в [`readme-pr.md`](readme-pr.md).
