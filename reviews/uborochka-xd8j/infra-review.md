# Ревью инфраструктуры — `uborochka-xd8j` (Lab 7)

- **Репозиторий:** `https://github.com/vstu-sii/uborochka-xd8j`
- **Проверенные версии:** ветка по умолчанию `main` (`0aa66ff`) и финальный тег `final` (`85c7d55`)
- **Дата ревью:** 2026-12-29

Команда построила аккуратную инфраструктуру на финальной ветке/теге `final` (автомиграции, staging-override, мониторинг с трассировкой и персистентные лимиты в PostgreSQL), но не довела эти изменения до `main`. Ниже разобраны плюсы, слабые места и идеи, которые стоит перенять.

## 1. Compose и окружения

**Что устроено умно (в `final`):**
- В `compose.yml` миграции запускаются автоматически до старта приложения через `depends_on: migrate: condition: service_completed_successfully`, с флагом `psql -v ON_ERROR_STOP=1`, а образ БД зафиксирован по digest (`postgres:16.15-alpine@sha256:aa6cb33...`).
- В `compose.yml` для `env_file` задано `required: false`, поэтому проект можно поднять локально в baseline-режиме без обязательного `.env`.
- `compose.staging.yml` переиспользует базовый `compose.yml` через `!override` для портов (`8001:8000`, `5433:5432`), отдельного `pgdata_staging` и `.env.staging`, не дублируя описание сервисов.

**Что можно улучшить:**
- На `main` до сих пор лежит устаревший `docker-compose.dev.yml` лабы 3 (с заглушкой `src/main.py`, ручным профилем `tools` для `migrate` и опечаткой `compose.dev.yml` в комментарии на строке 60).
- И в `docker-compose.dev.yml` (`main`), и в `compose.yml` (`final`) порты `"5432:5432"` и `"8000:8000"` захардкожены без переменных `${POSTGRES_PORT:-5432}` / `${APP_PORT:-8000}` — на машине с уже запущенным PostgreSQL контейнер `db` падает.
- В `Dockerfile` на `main` dev-инструменты (`ruff`, `black`, `pytest`) ставятся прямо в прод-образ. На `final` это исправили через `requirements.txt` и `requirements-dev.txt`, но в `README.md` указан очень свежий `Python 3.14.2` и Unix-команда `. .venv/bin/activate`, не работающая в PowerShell.

## 2. CI/CD и деплой

**Что устроено умно:**
- На `final` добавлены `.github/workflows/deploy.yml` и `rollback.yml`: перед деплоем прогоняются `pip install --require-hashes -r requirements-dev.txt`, `ruff`, `black`, `pytest`, затем сборка Docker-образа, вызов Render deploy hook и проверка `GET /health` в цикле (до 30 попыток) на совпадение `commit` с целевым `GITHUB_SHA`.
- Хорошо выстроены `quality-gates.yml` (5 независимых job'ов: `fast-checks`, `full-evals`, `critical-tests`, `security-replay`, `quality-verdict`) с `concurrency` и загрузкой артефактов.

**Слабые места:**
- На `main` workflow `deploy.yml` и `rollback.yml` отсутствуют, а `ci.yml` проверяет только `ruff check src`, `black --check src` и `docker build` — **не запускает `pytest`**.
- `deploy.yml` в `final` настроен на `push: branches: [main]`, хотя сам `final` так и не был влит в `main`.
- Использование бесплатного Render для прода приводит к внешним ограничениям: при проверке `GET https://uborochka-xd8j.onrender.com/health` 29.12.2026 сервис вернул `HTTP 429 Too Many Requests`.

## 3. Мониторинг и наблюдаемость

**Что устроено умно (в `final`):**
- Полноценный локальный стек `monitoring/compose.monitoring.yml`: Prometheus, Loki, Tempo, Alloy и Grafana с provisioned-дашбордом и 2 алертами (`Аномальный расход токенов`, `Сработали лимиты пользователя`).
- В `src/main.py` настроены JSON-логи (`JsonFormatter`) с автоматическим подмешиванием `trace_id` из OpenTelemetry (`OTEL_EXPORTER_OTLP_ENDPOINT`) — удобно переходить от логов в Loki к трейсам в Tempo.
- Отдельный оверрайд `monitoring/compose.metrics-auth.yml` защищает `/metrics` Bearer-токеном через файл (`/etc/prometheus/metrics_token`), не передавая секрет через env.
- В `observability/langfuse_reporter.py` сделана безопасная трёхуровневая работа: `live` → локальный `outbox` JSONL → `disabled` (ошибки отправки никогда не роняют пайплайн).

**Слабые места:**
- Алерт `Аномальный расход токенов` в `monitoring/grafana/provisioning/alerting/alerts.yml` оставлен со smoke-порогом `$A > 1` токен за 5 минут (при реальной нагрузке будет срабатывать постоянно).
- Стек мониторинга работает локально с Docker-логами, но не собирает телеметрию с прод-инстанса на Render.

## 4. Лимиты и деградация

**Что устроено умно:**
- **Персистентные лимиты (`backend/limits/service.py` в `final`):** перед обращением к модели выполняется атомарная транзакция в PostgreSQL с `SELECT ... FOR UPDATE` (`reserve_usage`), проверяющая `DAILY_REQUEST_LIMIT`, `DAILY_TOKEN_LIMIT` и `MONTHLY_BUDGET_USD`, а после ответа модели резерв корректируется по факту (`add_usage_tokens`). При превышении возвращается HTTP 429 и увеличивается метрика `limit_triggers_total`.
- **Устойчивость провайдера (`backend/providers.py` в `final`):** ограниченные ретраи с backoff и учётом `Retry-After` для `429`/`503`/`ConnectError`, проверка ответа через Pydantic (`GigaChatAssessmentSchema`), удаление временных файлов в `finally` и автоматический fallback на эвристику `BaselineProvider` (`degraded=true`).
- **Офлайн-проверки (`tests/test_limits.py`, `tests/test_degradation.py`, `security/contour.py`):** все 76 тестов на `main` прошли за `8.94 с` — проверяют лимит файла `10 МБ`, лимит батча `50`, rate limiter, удаление EXIF, блокировку опасных советов и честный отчёт при полном падении API (`coverage: 0.0`, `pass: False`).

**Слабые места:**
- Судя по `docs/evidence/lab6/production-release.md` на `final`, на самом проде основной провайдер `GigaChat` не работает из-за ошибки формата credentials и отвечает через fallback (`degraded=true`).
- In-memory `RateLimiter` в `security/contour.py` привязан к памяти одного процесса (хотя квоты в PostgreSQL в `backend/limits/service.py` эту проблему уже закрывают для прод-контура `final`).

## Что заберём себе

1. **Атомарное резервирование лимитов в PostgreSQL (`SELECT ... FOR UPDATE` + корректировка по факту)** из `backend/limits/service.py` — защищает от гонок и перерасхода бюджета при параллельных запросах лучше, чем счётчики в памяти.
2. **Оверрайд `compose.staging.yml` с `!override` и автоматический сервис `migrate` через `condition: service_completed_successfully`** из `final:compose.yml` — позволяет гарантировать применение всех SQL-миграций при каждом старте без дублирования Compose.
3. **Проверку `commit` на `/health` после деплоя** в `deploy.yml` / `rollback.yml` — простой способ сразу убедиться, что на прод реально выкатился нужный SHA.
