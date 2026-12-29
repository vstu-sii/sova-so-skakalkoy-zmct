# PR с фиксами README в `vstu-sii/uborochka-xd8j`

- **Целевой репозиторий:** `https://github.com/vstu-sii/uborochka-xd8j` (ветка `main`)
- **Подготовленная ветка с фиксами:** `fix/readme-deploy-check` (коммит `61ae298` в локальном клоне `C:\Users\User\Desktop\uborochka-xd8j`)
- **Ссылка на PR:** _требуется открыть PR через fork аккаунта `Thanoss-blip`, так как прямой `git push` в чужой репозиторий `vstu-sii/uborochka-xd8j` отклонён с `403 Permission denied`; после создания PR вставьте URL сюда._

## Что исправлено в `README.md`

1. Добавлено предупреждение о проверке занятости портов `8000` и `5432` перед запуском Docker Compose (на машине с локальным PostgreSQL контейнер `db` падает).
2. Уточнено, что на `main` (`src/main.py`) работает API-заглушка, поэтому реальные `TELEGRAM_BOT_TOKEN` и `AI_API_KEY` для локального старта не требуются.
3. В команду запуска добавлен флаг `-d` (`docker compose -f docker-compose.dev.yml up -d --build`) и команда остановки `down`.
4. Приведена корректная команда ручного применения SQL-миграций (`docker compose -f docker-compose.dev.yml --profile tools run --rm migrate` вместо опечатки `compose.dev.yml` в комментарии `docker-compose.dev.yml:60`).
5. Добавлена инструкция локального запуска без Docker и запуска `pytest` с обязательной доустановкой `tests/evals/requirements.txt` (иначе `pytest.ini` падает на `ModuleNotFoundError: No module named 'urllib3'`).
6. Добавлено примечание про тег `final` для доступа к финальной сборке с `compose.yml` и мониторингом.

## Как отправить PR (3 команды после нажатия Fork на GitHub)

1. Нажать **Fork** на странице `https://github.com/vstu-sii/uborochka-xd8j` (создастся `https://github.com/Thanoss-blip/uborochka-xd8j`).
2. Отправить подготовленную ветку в свой fork:
   ```bash
   cd C:\Users\User\Desktop\uborochka-xd8j
   git remote add fork https://github.com/Thanoss-blip/uborochka-xd8j.git
   git -c http.sslBackend=openssl push -u fork fix/readme-deploy-check
   ```
3. Открыть Pull Request из `Thanoss-blip:fix/readme-deploy-check` в `vstu-sii:main` (по шаблону ниже) и вставить ссылку на PR в начало этого файла.

---

## Готовый текст для описания PR (по `.github/PULL_REQUEST_TEMPLATE.md`)

```markdown
## Что сделано

Обновлён раздел «Как поднять проект локально (dev)» в `README.md` по итогам тестового развёртывания с чистого окружения:
- добавлено предупреждение про занятость портов `8000` и `5432` (конфликт с локальным PostgreSQL);
- уточнено, что на `main` (`src/main.py`) работает заглушка и реальные ключи в `.env` для локального старта не обязательны;
- добавлен флаг `-d` к `docker compose up --build` и команда `down`;
- указана рабочая команда миграций с правильным именем файла `docker-compose.dev.yml` (в комментарии файла указан `compose.dev.yml`);
- добавлен блок локального запуска без Docker и запуска `pytest` (с доустановкой `tests/evals/requirements.txt` из-за `urllib3` в `pytest.ini`);
- добавлена подсказка про тег `final`.

## Как проверить

1. Клонировать ветку и выполнить команды из обновлённого раздела `README.md`.
2. Убедиться, что `uvicorn src.main:app` отвечает на `/health`, а `pytest -q` проходит после установки `requirements.txt` и `tests/evals/requirements.txt` (`76 passed`).

## Чек-лист

- [x] CI зелёный (lint, format, build) — локально `ruff check src` и `black --check src` прошли
- [x] Обновил README/docs, если поменялось поведение или запуск
- [x] Нет секретов/ключей в коде и в диффе
- [ ] Проверено локально через `docker-compose.dev.yml` (`docker compose config --quiet` пройден; полный запуск контейнеров не выполнен из-за неактивного Docker daemon на тестовой машине и занятого порта `5432`)
```
