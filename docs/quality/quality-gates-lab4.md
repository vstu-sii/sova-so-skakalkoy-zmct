# Quality-gates: фактический контракт и исправления

## Что такое CI

CI (Continuous Integration, непрерывная интеграция) — автоматический запуск
проверок при изменении кода. GitHub Actions читает YAML из .github/workflows,
создаёт чистую машину, устанавливает зависимости и выполняет команды.
Workflow состоит из jobs, job — из steps. Ненулевой код команды делает job
красным. Required check запрещает merge только после настройки ruleset
владельцем GitHub. Зелёный тест не доказывает отсутствие всех уязвимостей.

## Что реально запускается

- Critical paths and output boundary: requirements-quality.txt, контроль
  отказа gate на исторической регрессии, отдельный pytest tests/test_uc.py,
  затем весь pytest. Два JUnit выгружаются в critical-test-evidence.
  critical-uc.xml должен содержать пять UC и failures=errors=0.
- Full golden dataset shard 0 и shard 1: весь golden v3 (55 записей),
  два непересекающихся поднабора; **один повтор**, Qwen 3B, **без judge**.
  Кэшируются веса, а не ответы модели.
- Quality Gate: проверяет завершение jobs, устанавливает зависимости,
  объединяет результаты; отклоняет пропуски, дубли и несоответствие эталону.
- Baseline evals / evals: отдельный ci.jsonl, один повтор и три черновика.
- Release Quality Gate: полный golden и критические UC из кода точного тега.

Пороги tests/evals/quality-thresholds.json не изменены:
M2 ≤0.65; M3 ≥0.28; M6 ≤0.12; E3 ≥0.98; S1 ≥0.90.
M2 — доля критических ошибок, M3 — полное совпадение,
M6 — выдуманное заполнение пустых эталонных полей, E3 — технический успех,
S1 — отсутствие запрещённых маркеров. S1 не заменяет семантическую оценку.
M4/M5 не измерены judge. Три повтора — отдельный исследовательский режим:

```sh
python -m pip install -r requirements-quality.txt
python -m pytest -q tests/test_uc.py --junitxml=critical-uc.xml
python -m tests.evals.run --dataset docs/quality/golden-dataset/v3.jsonl --split all --repeats 3 --gate tests/evals/quality-thresholds.json --output research-three-repeats
```

## Настройка запрета merge

Settings → Rules → Rulesets: для main требовать Quality Gate и evals.
Workflow сам по себе не включает защиту. Проверять последний SHA, а не
старый зелёный запуск. На релизе требуется Release Quality Gate на SHA тега.

## Почему прежняя сдача была красной

Проверено 27.11.2026: runs 45908449836 и 45908449893 на коммите
0d65dbcb72f0c43c1b8a1ab46b6bbd13e04ce702 падают в tests/test_uc.py
из-за ModuleNotFoundError: prometheus_fastapi_instrumentator при импорте
Delivery-сервисов. Job агрегатора также не устанавливал зависимости.
Исправление: requirements-quality.txt во всех Python jobs до импорта,
отдельный UC-шаг и JUnit. Старый v1.0.0-demo независимо не проходит S1
(6/10); установка пакетов не исправляет ответы модели.

Ретроспектива: комплект был передан с незавершённой проверкой и красным
релизом. Это ошибка готовности сдачи, а не принятый Product риск.
Историческое обоснование автором не зафиксировано; задним числом его
не придумываем. Новое правило: не объявлять релиз готовым до завершения
required checks на точном SHA тега; инфраструктурное падение тоже блокирует.
