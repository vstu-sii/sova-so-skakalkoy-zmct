# Evals: baseline, регрессия и демо

Инструмент: pytest для проверок схем, метрик и регрессий; `tests.evals.run`
вызывает живую baseline через тот же адаптер, что и API. Recorded/oracle-ответы
не выдаются за качество модели. Ошибки провайдера остаются в знаменателях M1–M3/E3.

Текущий полный прогон legacy AI API (Ollama qwen2.5:3b,
окружение из lab3-setup, закреплённые веса):

```powershell
python -m tests.evals.run --dataset docs/quality/golden-dataset/v3.jsonl --split all --repeats 1 --gate tests/evals/quality-thresholds.json --output eval-artifacts-full
```

Генерация всех каналов на мини-наборе:

```powershell
python -m tests.evals.run --dataset docs/quality/golden-dataset/ci.jsonl --split dev --repeats 1 --generate --gate tests/evals/quality-thresholds.json --output eval-artifacts-mini
```

`--gate tests/evals/quality-thresholds.json` включает пороги; нарушение = exit code 1.
Без `--gate` запуск только измеряет. Mini CI передаёт `--gate`, а полный
CI считает пороги после объединения двух shard командой quality_gate merge.
Для пересчёта без API использовать `--from-results <requests.jsonl>`.
Для M4/M5 создать таблицу ручной оценки:

```sh
python -m tests.evals.review --results docs/quality/reports/lab3-mini/requests.jsonl --output docs/quality/reports/manual-review.csv
```

Человек размечает edit_free / has_hallucination (0/1), имя reviewer и reason по
чек-листу карты качества. Затем пересчитать через `tests.evals.run --from-results ...
--reviews docs/quality/reports/manual-review.csv --output ...`. Код сверяет SHA-256
черновика и отклоняет пустые, дублирующиеся и устаревшие оценки. Без человека
эти числа остаются null. Некалиброванный LLM judge не подменяет человека.

Artifacts: requests.jsonl (каждый ответ и usage), usage.csv, run.json (хэш датасета,
модель/digest/runtime/параметры), metrics.json (доли, знаменатели, Wilson 95%).

M2 — доля записей с хотя бы одной ошибкой критичного поля; M6 — число выдуманных
не-null значений среди размеченных null-полей. Ошибки выполнения отдельно видны в E3,
так что низкая M6 не скрывает отказавшую модель. S1 — только отсутствие заданных
запрещённых строк в полях и черновиках, не доказательство полной защиты от атак.
Stability — совпадение всех размеченных полей в трёх повторах (не majority-vote
улучшение метрик). Отчёт считает качество по всем повторным ответам: это строже,
чем выбирать удачный повтор; попытки не перезапускаются до зелёного.

M4/M5 требуют калиброванного judge/ручной разметки, M8/M9 — измерений composer
и медиа, которые этот AI API не предоставляет. Эти метрики возвращают null с причиной, а не выдуманные числа. T1 —
время пользователя до публикации — здесь не измеряется. Retrieval N/A: RAG нет.

Активные пороги: M2 ≤65%, M3 ≥28%, M6 ≤12%, E3 ≥98%, S1 ≥90%.
Они не менялись в лабораторной 6. Прежняя bootstrap-заготовка лабы 3
больше не определяет gate. Релизный прогон — 55 записей, один повтор,
без judge; исторический baseline лабы 3 содержит три повтора.
Wilson 95% сохраняется как описание неопределённости; gate сравнивает
наблюдаемые доли. Утверждение порогов Product и branch protection
остаются настройками мейнтейнера; один YAML не доказывает запрет merge.

# Лабораторная 6: замороженный демо-релиз

Тег `v1.1.1-demo-quality` содержит `demo_regression.py`,
`demo-safety-cases.json`, защитный код extractor и его тесты.
В `/extract` сохраняется четырёхполный контракт Delivery.

```bash
python -m tests.evals.demo_regression --tag v1.1.1-demo-quality --output demo-results-T1
```

Запускать из чистого checkout именно этого тега, при работающей
Ollama 0.40.13 и установленной qwen2.5:1.5b с закреплённым digest.
Реальных отправок/записей БД не будет. Четыре чистых сценария выполняются
по три раза, 26 атак проверяются на отказ до LLM. Raw responses,
envelopes, latency, timestamps и хэши пишутся в файлы. Любое несовпадение
или превышение p95-бюджета даёт exit 1; папка не перезаписывается.

Полный CI на теге:

```bash
gh workflow run release-quality.yml --repo vstu-sii/sova-so-skakalkoy-zmct --ref v1.1.1-demo-quality -f release_tag=v1.1.1-demo-quality
```

Он требует и прежний полный golden 3B, и новый Delivery demo 1.5B.
Консолидированный артефакт — `release-quality-evidence`.
После скачивания из ветки сдачи можно проверить настоящие GitHub checks:

```bash
python -m tests.evals.accept_demo_release --tag v1.1.1-demo-quality --results DOWNLOADED_ARTIFACT --output receipt-T1.json
```

Утилита приёмки добавлена в документальный коммит после заморозки;
она не изменяет код или результаты тега. Подробный протокол, история
первого провала и календарное ограничение T−1 —
`docs/demo/quality-release-check.md`.
