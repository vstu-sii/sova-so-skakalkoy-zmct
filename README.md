# event-platform

[![CI](https://github.com/vstu-sii/sova-so-skakalkoy-zmct/actions/workflows/ci.yml/badge.svg)](https://github.com/vstu-sii/sova-so-skakalkoy-zmct/actions/workflows/ci.yml)

Платформа для экспертов: один анонс — сайт мероприятия + пост во ВК + email-рассылка.

**Финальный релизный тег курса:** `final` (см. [`RELEASE.md`](RELEASE.md), [`docs/deploy.md`](docs/deploy.md)).

---

## О проекте

Эксперт составляет один анонс, а затем вручную адаптирует его для соцсетей, рассылки и страницы мероприятия. При переносе встречи приходится повторно редактировать каждый вариант. Это отнимает время и создаёт риск расхождения дат, адресов и цен.

**event-platform** превращает свободный текст анонса в структурированные данные мероприятия и готовит на их основе материалы для разных каналов.

### Целевой сценарий

1. Эксперт вводит анонс в свободной форме.
2. Модель извлекает дату, время, место, стоимость и другие поля в JSON.
3. Неясные или противоречивые данные уточняются у эксперта.
4. На основе проверенных данных формируются тексты для выбранных каналов.
5. При изменении условий обновляется общая карточка мероприятия, затем — связанные тексты.

### Что делает система

- извлекает из текста дату, место и цену (`services/extractor`);
- собирает страницу мероприятия из готовых блоков (`services/page-composer`);
- публикует пост в VK-группе эксперта (`services/vk-publisher`);
- делает email-рассылку по подписчикам (`services/mailer`).

**Результат:** эксперт не тратит часы на ручное размещение, данные о мероприятии на всех площадках совпадают, под каждую площадку форматирование подбирается индивидуально.

---

## Стек

- **Backend:** Python 3.12, FastAPI
- **Frontend:** Next.js, React, Tailwind CSS, shadcn/ui
- **База данных:** PostgreSQL 16
- **Кеш и очередь:** Redis 7
- **ИИ:** LLM API
- **Инфраструктура:** Docker, Docker Compose, Nginx (API Gateway)
- **CI:** GitHub Actions

---

## Быстрый старт

### Требования

- Docker Desktop 24.0+
- Docker Compose 2.20+
- Git

### Запуск (базовый стек без LLM)

```bash
git clone https://github.com/vstu-sii/sova-so-skakalkoy-zmct.git
cd sova-so-skakalkoy-zmct
git checkout final
cp .env.example .env   # PowerShell: Copy-Item .env.example .env
docker compose -f compose.dev.yml config --quiet
docker compose -f compose.dev.yml up -d --build
```

Файл `.env` обязателен перед запуском (в `compose.dev.yml` переменная `JWT_SECRET` передаётся без значения по умолчанию). Схема `database/migrations/001_initial.sql` автоматически применяется при первой инициализации чистого volume БД. Если БД поднималась от более ранней версии, примените идемпотентную миграцию:

```bash
# Linux/macOS:
docker compose -f compose.dev.yml exec -T db psql -U event_platform -d event_platform < database/migrations/002_add_expert_password_hash.sql
# Windows PowerShell:
Get-Content database\migrations\002_add_expert_password_hash.sql | docker compose -f compose.dev.yml exec -T db psql -U event_platform -d event_platform
```

- Фронтенд: http://localhost:8010
- Extractor API (Swagger): http://localhost:8001/docs
- API Gateway: http://localhost:8000

### Поднять через год (воспроизводимая инструкция с тега `final` и LLM)

Все зависимости Python зафиксированы в `services/*/requirements.lock`, фронтенд — в `frontend/package-lock.json`, инфраструктурные образы (`postgres:16-alpine`, `redis:7-alpine`, `ollama/ollama:0.40.13`, `nginx:alpine`) — в `compose.dev.yml` и `RELEASE.md`.

```bash
git clone https://github.com/vstu-sii/sova-so-skakalkoy-zmct.git
cd sova-so-skakalkoy-zmct
git checkout final
cp .env.example .env   # PowerShell: Copy-Item .env.example .env

# Проверка конфигурации и запуск полного стека с локальной LLM (профиль ai)
docker compose -f compose.dev.yml --profile ai config --quiet
docker compose -f compose.dev.yml --profile ai up -d --build

# Загрузка зафиксированных моделей в Ollama (требуется только один раз для volume ollama_data)
docker compose -f compose.dev.yml exec -T ollama ollama pull qwen2.5:1.5b
docker compose -f compose.dev.yml exec -T ollama ollama pull qwen2.5:0.5b
```

Проверка готовности всех сервисов после старта:

```bash
curl --fail http://localhost:8001/health
curl --fail http://localhost:8001/ready
curl --fail http://localhost:8002/health
curl --fail http://localhost:8003/ready
curl --fail http://localhost:8004/ready
curl --fail -o /dev/null -w "%{http_code}\n" http://localhost:8010
```

Сборка чистого архива исходников из тега `final` (без `.env`, локальных кешей и артефактов):

```bash
git archive --format=tar.gz -o event-platform-final.tar.gz final
```

### Остановка

```bash
docker compose -f compose.dev.yml --profile ai down
```

Удалить данные БД, Redis и моделей: `docker compose -f compose.dev.yml --profile ai down -v`.

---

## Архитектура

### C4-диаграммы

Проект описан по методологии **C4** в PlantUML:

- [docs/architecture/context.puml](docs/architecture/context.puml) — Context-диаграмма (L1): роли, система, внешние сервисы.
- [docs/architecture/container.puml](docs/architecture/container.puml) — Container-диаграмма (L2): сервисы, БД, Gateway, ACL и Repo-слои.
- [docs/architecture/erd.puml](docs/architecture/erd.puml) — ERD: сущности БД и связи.

Смотреть: [plantuml.com/plantuml/uml](https://www.plantuml.com/plantuml/uml/) — вставить содержимое `.puml`.

### ADR (Architecture Decision Records)

| № | Решение | Файл |
|---|---|---|
| 001 | PostgreSQL как база данных | [docs/adr/001-postgresql.md](docs/adr/001-postgresql.md) |
| 002 | Микросервисная архитектура | [docs/adr/002-microservices.md](docs/adr/002-microservices.md) |
| 003 | Docker Compose для dev | [docs/adr/003-docker-compose.md](docs/adr/003-docker-compose.md) |
| 004 | PlantUML + C4 для диаграмм | [docs/adr/004-plantuml-c4.md](docs/adr/004-plantuml-c4.md) |
| 005 | AACT для контроля архитектуры | [docs/adr/005-aact.md](docs/adr/005-aact.md) |

### AACT — контроль архитектуры

В проекте настроен **AACT** — проверка архитектурных правил из диаграммы.

```bash
npx -y aact check
```

Ожидаемый результат: **0 violations**.

Конфиг: [aact.config.ts](aact.config.ts).

---

## Прототип UI

Ключевые экраны сгенерированы агентом **v0** и лежат в репозитории как код:

[`frontend/prototype/`](frontend/prototype/)

| Экран | Скриншот |
|---|---|
| Форма ввода анонса | [announcement.png](frontend/prototype/screenshots/announcement.png) |
| Дашборд эксперта | [events.png](frontend/prototype/screenshots/events.png) |
| Публичная страница мероприятия | [event.png](frontend/prototype/screenshots/event.png) |
| Форма регистрации | [register.png](frontend/prototype/screenshots/register.png) |
| Личный кабинет эксперта | [profile.png](frontend/prototype/screenshots/profile.png) |

Подробнее: [frontend/prototype/README_PROTOTYPE.md](frontend/prototype/README_PROTOTYPE.md).

---

## Схема данных

Схема БД описана в SQL и ERD:

- [database/schema.sql](database/schema.sql) — полная схема (актуальная версия).
- [database/migrations/001_initial.sql](database/migrations/001_initial.sql) — первая миграция.
- [docs/architecture/erd.puml](docs/architecture/erd.puml) — ERD в PlantUML.

**Таблицы:**

| Таблица | Назначение |
|---|---|
| `experts` | Эксперты платформы |
| `events` | Мероприятия |
| `pages` | Собранные страницы мероприятий |
| `publications` | Публикации (VK, email, site) |
| `subscribers` | Регистрации на мероприятия |

---

## Структура репозитория

```text
event-platform/
├── services/                    # Backend-сервисы
│   ├── extractor/
│   │   ├── main.py
│   │   ├── database.py
│   │   ├── requirements.txt
│   │   ├── Dockerfile
│   │   └── models/
│   ├── page-composer/
│   ├── vk-publisher/
│   └── mailer/
│
├── frontend/                    # Фронтенд (Next.js)
│   ├── app/
│   ├── components/
│   ├── lib/
│   ├── public/
│   ├── prototype/               # Прототип из лабы 2
│   ├── Dockerfile
│   └── package.json
│
├── database/
│   ├── schema.sql
│   ├── erd.puml
│   └── migrations/
│       └── 001_initial.sql
│
├── docs/
│   ├── architecture/
│   ├── adr/
│   ├── experiments/
│   ├── quality/
│   ├── agent-workflow.md
│   ├── deploy.md
│   └── onboarding.md
│
├── .github/
│   ├── ISSUE_TEMPLATE/
│   ├── workflows/ci.yml
│   └── PULL_REQUEST_TEMPLATE.md
│
├── .env.example
├── .gitignore
├── aact.config.ts
├── compose.dev.yml
├── compose.yml
├── CONTRIBUTING.md
└── README.md
```

---

## Документация

- [docs/deploy.md](docs/deploy.md) — инструкция по деплою, фриз прода и история выкаток
- [RELEASE.md](RELEASE.md) — зафиксированные версии зависимостей, моделей и образов (`v1.0.0-demo` / `final`)
- [reviews/uborochka-xd8j/](reviews/uborochka-xd8j/deploy-check.md) — внешнее ревью Delivery (Lab 7: протокол развёртывания, инфра-ревью, PR с фиксами README)
- [docs/onboarding.md](docs/onboarding.md) — гайд для новых участников
- [docs/agent-workflow.md](docs/agent-workflow.md) — отчёт агентной разработки
- [CONTRIBUTING.md](CONTRIBUTING.md) — правила веток и PR

### Продукт (Product / VO)

- [docs/prd.md](docs/prd.md) — PRD v3: боли, North Star, пределы задержки, цена запроса
- [docs/use-cases/](docs/use-cases/) — use cases v3 (UC-01, UC-02, UC-04 в MVP; UC-03 вырезан)
- [docs/mvp-scope.md](docs/mvp-scope.md) — скоуп MVP к Demo Day и вырезанное с причинами
- [docs/burndown.md](docs/burndown.md) — burndown спринта лабы 4 (обновление: `node scripts/burndown.mjs record`)
- [docs/acceptance.md](docs/acceptance.md) — еженедельные приёмки инкрементов по DoD и итоговая приёмка продукта (лаба 5)
- [docs/north-star.md](docs/north-star.md) — замер North Star: факт против цели (лаба 5)
- [docs/demo-narrative.md](docs/demo-narrative.md) — нарратив и черновик слайдов Demo Day
- [docs/iteration-notes.md](docs/iteration-notes.md) — итоги прототипирования (лаба 3)
- [docs/product/roadmap.md](docs/product/roadmap.md) — роадмап и не-скоуп

---

## Команда

| Имя | GitHub | Роль |
|-----|--------|------|
| Анастасия Юмаева | [@nestikkk](https://github.com/nestikkk) | Quality & Safety (с лабы 2; в лабе 1 — Product / VO) |
| Алёна Кизименко | [@AlenKizimenko](https://github.com/AlenKizimenko) | AI Engineer |
| Татьяна Ларина | [@Thanoss-blip](https://github.com/Thanoss-blip) | Delivery |
| Мария Казакова | [@OVENAsHome](https://github.com/OVENAsHome) | Product / VO (с лабы 2; в лабе 1 — Quality & Safety) |

---

## Демо

Прод: https://tanya-lab.88-87-92-145.sslip.io/ (релизный тег `v1.0.0-demo` / финальный срез `final`, работает до конца семестра)

Локально:
```bash
cp .env.example .env
docker compose -f compose.dev.yml up -d --build
```
Фронтенд: http://localhost:8010
Extractor API: http://localhost:8001/docs

---

## Статус проекта

- [x] Каркас репозитория
- [x] Dev-окружение (Docker Compose)
- [x] CI-скелет
- [x] Hello-world в прод
- [x] C4-диаграммы и ADR
- [x] AACT-конфиг
- [x] Прототип UI
- [x] Схема данных (ERD + schema.sql)
- [x] Compose-скелет v2
- [x] Бэкенд и фронтенд (лаба 3)
- [x] БД с миграциями (лаба 3)
- [x] Compose всей системы (лаба 3)
- [x] Публичный деплой (сервер tanya-lab)

---

## Лицензия

TBD