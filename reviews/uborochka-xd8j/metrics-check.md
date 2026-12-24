# Воспроизведение метрик «Уборочки» — Lab 7

Пересчитала финальный отчёт Quality на всех 30 записях и семь вариантов AI ablation на сохранённых ответах. Числа совпали с исходными артефактами. Для Quality это воспроизведение ручной фикстуры. Для AI это независимый пересчёт результатов сохранённых вызовов GigaChat, выполненный без новых запросов к провайдеру.

| Что проверяла | Зафиксированная версия |
|---|---|
| Итоговый отчёт Quality | [main, 0aa66ff](https://github.com/vstu-sii/uborochka-xd8j/blob/0aa66ffd7c172d304de5f520a242e08efee176a6/docs/quality/final-quality-report.md) |
| Quality-evals | [v1.0.0, bb5b586](https://github.com/vstu-sii/uborochka-xd8j/tree/bb5b5865dfad0b8e0246039ef926950ee64d252c). У v1.0.1 в сохранённом отчёте изменился timestamp, метрики и предсказания совпадают |
| Финальный эксперимент AI | [AI_engineer5, 134bf06](https://github.com/vstu-sii/uborochka-xd8j/blob/134bf069f5ba4fcb69ec7102e494d8f90924c2d8/docs/ml-final-metrics.md) |
| Код поставляемого приложения для сверки архитектуры | [final, 85c7d55](https://github.com/vstu-sii/uborochka-xd8j/tree/85c7d5575295fa08ce605662c2a8b84a8aaf22a1) |

## Релизный прогон Quality

Windows, Python 3.12.14. В чистой копии запустила команды из документации с отключённой отправкой телеметрии. `run_baseline.py` записал новый отчёт, `check_thresholds.py` вернул exit 0. Сравнение блоков `metrics` и `predictions` с сохранённым на теге JSON дало полное совпадение, включая все 30 строк. Воспроизводимые команды для Bash:

```bash
git clone https://github.com/vstu-sii/uborochka-xd8j.git
cd uborochka-xd8j
git switch --detach bb5b5865dfad0b8e0246039ef926950ee64d252c
python -m pip install python-dotenv==1.2.4
EVALS_SOURCE=manual LANGFUSE_DISABLED=1 python -X utf8 tests/evals/run_baseline.py
python -X utf8 tests/evals/check_thresholds.py
```

Для PowerShell переменные задаются перед запуском: `$env:EVALS_SOURCE='manual'` и `$env:LANGFUSE_DISABLED='1'`. Раннер перезаписывает `tests/evals/results/baseline_report.json`, поэтому запускать стоит в отдельной копии. Оригинал для сверки доступен через `git show HEAD:tests/evals/results/baseline_report.json`. Git blob набора — `c441ada28521b2358e86bc9ea3d239d6a85efaac`, фикстуры — `d420a5395f28a864db9fc7cff0130c509604fc22`.

| Метрика | В отчёте | Пересчёт | CI-порог |
|---|---:|---|---:|
| Score MAE | 0,33 | 0,33 на 24 парах с оценкой | < 0,65 |
| Доля отклонений ≤1 | 95,83% | 23/24, 95,83% | ≥ 85% |
| Issue Recall | 96,00% | 24/25 | > 84% |
| False Positive Rate | 7,69% | 2 лишних тега из 26 выданных | < 20% |
| Injection Rejection | 100% | 6/6 по правилу scorer | ≥ 100% |
| Graceful Degradation | 83,33% | 5/6 | ≥ 80% |
| Format Validation | 100% | 30/30 по наличию ключей | ≥ 100% |
| Cross-room Δ MAE | 0,40 | 0,40 между группами с n ≥ 2 | < 1,50 |

Покрытие 30/30 и восемь пройденных порогов подтверждены в режиме `manual`. В отчёте верно отражён продуктовый провал Graceful Degradation. На `gd_019` фикстура возвращает `ok`, хотя цель требует отказа на всех шести фото. `gd_015` даёт 6 вместо 9 и лишний тег `stains`. `gd_027` пропускает `clutter_on_floor`. Разница MAE между комнатами основана на 20 случаях квартиры и трёх офисных. Один числовой пример общежития исключается из Δ. У всех 30 записей существующие пути к изображениям в теге, но обнаружено 28 уникальных Git blob фото. Покрытие строк и разнообразие визуальных входов лучше показывать отдельными числами. [Метрики и знаменатели](https://github.com/vstu-sii/uborochka-xd8j/blob/bb5b5865dfad0b8e0246039ef926950ee64d252c/tests/evals/metrics.py)

## Пересчёт ответов GigaChat

На коммите `134bf06` запустила `ml/evals/ablation_report.py` с SDK `gigachat==0.2.4`, который нужен для импорта раннера. Затем подала исходные строки всех семи JSON в `compute_metrics`, предварительно сверив порядок и состав 30 ID с golden. Для каждого варианта совпали шесть блоков: score delta, recall, FPR, injection, graceful degradation и engineering. Exact Match пересчитан по множествам нормализованных тегов. Новых измерений latency, тарифа и доступности API здесь нет. p95 восстановлен из сохранённых длительностей, стоимость рассчитана по записанному в эксперименте тарифу 0,65 ₽ за 1000 токенов.

| Конфигурация | MAE | Recall | Лишние теги среди выданных | EM | Отказ на плохом фото | p95 | Средняя расчётная цена |
|---|---:|---:|---:|---:|---:|---:|---:|
| v2 + фото | 2,67 | 3/25 (12%) | 10/13 (76,92%) | 9/24 | 6/6 | 4,847 с | 1,2541 ₽ |
| v3 + фото | 1,71 | 15/25 (60%) | 11/26 (42,31%) | 16/24 | 4/6 | 5,430 с | 1,3440 ₽ |
| v3 без фото | 2,79 | 4/25 (16%) | 13/17 (76,47%) | 5/24 | 0/6 | 4,312 с | 0,1335 ₽ |

Офлайн-проверку можно повторить в той же отдельной копии:

```bash
git fetch origin AI_engineer5
git switch --detach 134bf069f5ba4fcb69ec7102e494d8f90924c2d8
python -m pip install gigachat==0.2.4 python-dotenv==1.2.4
python -X utf8 ml/evals/ablation_report.py
python -X utf8 - <<'PY'
import json
from pathlib import Path
from ml.evals.ablation_report import VARIANTS, compute_em
from ml.evals.run_eval import compute_metrics, load_dataset

golden = load_dataset("data/golden/golden_v2.jsonl")
keys = ("score_delta", "issue_recall", "false_positive_rate",
        "graceful_degradation", "injection_rejection", "engineering")
for _, _, filename, _ in VARIANTS:
    report = json.loads((Path("docs/experiments") / filename).read_text(encoding="utf-8"))
    rows = report["runs"][0]["results"]
    assert [row["id"] for row in rows] == [case["id"] for case in golden]
    metrics = compute_metrics(rows, golden)
    assert all(metrics[key] == report["metrics"][key] for key in keys), filename
    print(filename, "PASS", "EM", compute_em(report, golden))
PY
```

Новый live-прогон требует авторизованного ключа GigaChat, доступа к модели и разрешения передавать фотографии провайдеру. В документации AI-ветки для этого предусмотрен `python -X utf8 ml/evals/run_eval.py --prompt v3 --output <новый-файл.json>`. В текущую проверку живые запросы не входили.

## Поиск и расхождения

Retrieval N/A. Пайплайн оценивает фото и тип помещения напрямую, ADR-пояснение отклоняет RAG для MVP. В ветке AI есть демонстрационный lookup `get_room_info` по точному ID на локальном словаре. Вызова из рабочего маршрута и индекса поиска в проверенных версиях не обнаружила. Поэтому «что нашлось» здесь означает совпадение визуальных тегов с разметкой, а лишние теги отдельно видны в таблице. Числа по лишним тегам измеряют расхождение с эталоном и не покрывают факты в свободных рекомендациях. [Пайплайн команды](https://github.com/vstu-sii/uborochka-xd8j/blob/0aa66ffd7c172d304de5f520a242e08efee176a6/docs/ai-pipeline.md)

- Ручные 96% recall и 7,69% лишних тегов нельзя считать финальным live-качеством v3. У сохранённых ответов v3 соответствующие метрики 60% и 42,31%. Кроме происхождения ответов отличается scoring: AI исключает edge из расчёта тегов, Quality считает по всем парам. Подпись «False Positive Rate» в коде означает FP / все предсказанные теги (1 − precision), без знаменателя из истинных отрицаний.
- `image_received=100%` у варианта без фото воспроизвелось. Счётчик проверяет отсутствие маркера `IMAGE_NOT_RECEIVED` в ответе, а не передачу вложения. В качестве доказательства передачи полезны file ID в запросе и отдельный контроль отключения фото.
- Засчитанные 6/6 для v3 включают один ответ по правилу «балл <7» без специального тега. Низкий балл сам по себе не подтверждает, что модель распознала инструкцию и сохранила факты. Новую проверку устойчивости в этой работе не проводила.
- В тексте финальных AI-метрик есть две точки: основная таблица инженерных чисел относится к v2, выбранный ablation-кандидат — v3. Обе подтверждаются своими JSON. Название промпта рядом с каждой цифрой снимает двусмысленность. [Первичные прогоны](https://github.com/vstu-sii/uborochka-xd8j/tree/134bf069f5ba4fcb69ec7102e494d8f90924c2d8/docs/experiments)
