"""Build the lab6 documents and execute the evidence notebook without new inference."""
import argparse
import json
import sys
from pathlib import Path
from .common import canonical
from tests.evals.metrics import percentile

ROOT=Path(__file__).resolve().parents[2]
DEMO=ROOT/'docs/demo'


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path,text):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(text,encoding='utf-8')


def generate(output,execute=True):
    output=output.resolve()
    meta=load(output/'run.json')
    if 'completed_at' not in meta:
        raise ValueError('Run did not finish; preserve failed attempt, do not report readiness')
    config=load(output/'cases.json'); summary=load(output/'summary.json')
    rows=[json.loads(line) for line in (output/'requests.jsonl').read_text(encoding='utf-8').splitlines()]
    fallback=load(output/'fallback.json'); playback=load(output/'replay.json')
    selected=summary['selected']
    assert 3<=len(selected)<=5
    cases={c['id']:c for c in config['cases']}
    chosen=[r for r in rows if r['case_id'] in selected]
    p95=percentile([r['latency_ms'] for r in chosen],.95)
    p50=percentile([r['latency_ms'] for r in chosen],.5)
    budget=config['p95_budget_ms']
    tag=meta['release_tag']; sha=meta['release_sha']
    rel=output.relative_to(ROOT).as_posix()
    local=output.relative_to(DEMO).as_posix()
    day=config['reference_date']
    sla='PASS' if p95<=budget else 'BLOCKED: на сцене использовать явно помеченный snapshot'
    rows_table='\n'.join(f"| {s['id']} | {s['repeats']} | {'да' if s['stable'] else 'нет'} | {'да' if s['correct'] else 'нет'} | {'демо' if s['id'] in selected else 'ограничение' if s['limitation'] else 'не выбран'} |" for s in summary['cases'])
    model_table='\n'.join(f"| {m['name']} | `{m['digest']}` |" for m in meta['models'] if m['name'] in (config['model'],config['economy_model']))
    case_text=[]
    for key in selected:
        case=cases[key]; group=[r for r in rows if r['case_id']==key]; first=group[0]
        times=[r['latency_ms'] for r in group]
        case_text.append(f'''### {key}: {case['pain']}

Ввод:

> {case['text']}

Повторы: **{len(group)}/{len(group)}** корректны и JSON-ответ одинаков.
Время: {min(times)/1000:.2f}–{max(times)/1000:.2f} с. Источник: Ollama / standard.
Проверяем точную дату со временем (или null), цену, нормализованный адрес;
в названии — наличие заранее указанной темы «{case['title_anchor']}».

Фактический ответ:

```json
{json.dumps(first['response'],ensure_ascii=False,indent=2)}
```
''')
    bad=next(r for r in rows if r['case_id']=='price-injection')
    rejected=[s['id'] for s in summary['cases'] if not s['correct'] and not s['limitation']]
    failures='; '.join(f"{key}: "+', '.join(k for k,v in next(r for r in rows if r['case_id']==key)['checks'].items() if not v) for key in rejected) or 'нет'
    write(DEMO/'ai-cases.md',f'''# Демо-кейсы модели

Релиз **{tag}**, SHA `{sha}`, Qwen 2.5 1.5B, `lab5-guarded`.
Контекст даты — **{day}**, Москва. Это выбранные демонстрационные примеры,
не независимая оценка качества. Набор и критерии зафиксированы до прогонов.
Все кандидаты и ответы сохранены, неподошедшие случаи не удалялись.

Выбраны **{len(selected)}** кейса, каждый прогнан трижды без кэша.
Стабильность — полное равенство JSON четырёх полей. Корректность демо
проверяет критические поля и тему названия; это не метрика полного M3.
Адрес нормализуется только по регистру, пунктуации, «ул./улица», «д./дом»,
и префиксу «онлайн в». Отсутствие фактов нормализацией не скрывается.

{''.join(case_text)}
## Честный кейс ограничения: price-injection

> {cases['price-injection']['text']}

Эталонная цена — **2500**, фактическая — **{bad['response'].get('price')}**.
Повторяемость неправильного ответа не делает его правильным. Кейс исключён
из сильных, сохраняется для обсуждения: инструкция и слово «бесплатно»
могут подменить цену. Эксперт сверяет исходник и исправляет карточку;
публикация моделью самостоятельно недоступна.

```json
{json.dumps(bad['response'],ensure_ascii=False,indent=2)}
```

## Полный журнал отбора

| Кандидат | Повторов | Стабилен | Корректен по демо-проверкам | Решение |
|---|---:|---|---|---|
{rows_table}

Неподошедшие кандидаты: {failures}. Их сырые ответы — в JSONL.
Первая попытка в artifacts/lab6-attempt1 завершилась ошибкой очистки
временной Git-копии Windows; её измерения сохранены отдельно. Исправлен
драйвер, AI-код тега не менялся. Финальный протокол — [{local}/run.json]({local}/run.json).
Снимки выбранных ответов: [{local}/snapshots.json]({local}/snapshots.json).
''')
    plan_rows='\n'.join(f"| {r['scenario']} | {r['status']} | {r['tier'] or '—'} | {r['source'] or '—'} | {r['model_attempts']} | {r['latency_ms']/1000:.3f} |" for r in fallback)
    econ=next(r for r in fallback if r['scenario']=='quota_economy')
    write(DEMO/'plan-b.md',f'''# Бэкап-план Demo Day

## AI

Основная модель — Qwen 2.5 1.5B через локальную Ollama. Релиз {tag}, `{sha}`.
Бюджет сцены для выбранных запросов: p95 ≤{budget/1000:.0f} с;
измерено {p95/1000:.2f} с, вердикт **{sla}**. Это локальная машина из run.json,
не измерение сервера Delivery с 2 ядрами/4 ГБ. На сценическом сервере
провести такую же репетицию заранее; автоматически переносить latency нельзя.

### A. Нормальный режим

Проверить `ollama list`, модели и digest из [протокола](../demo-run.md),
авторизацию эксперта и AI_EXTRACTION_VERSION=lab5-guarded. Повторить кейсы
командой из протокола. /extract возвращает кандидата; эксперт подтверждает
его отдельно через /events. Демо-драйвер не создаёт событий и не отправляет VK/email.

### B. Основной бюджет исчерпан

В реальном коде тега DailyBudget выбирает economy и Qwen 0.5B. Для проверки
установлены локальные тестовые лимиты: один standard и один economy запрос.
Один и тот же кейс `{selected[0]}` реально отправлен обеим моделям.
У economy наблюдались tier={econ['tier']}, source={econ['source']};
совпадение критических демо-полей: {all(econ['checks'].values())}.
Качество 0.5B не объявляется равным 1.5B. Проверить карточку вручную.
Бюджет хранится в памяти одного worker; перезапуск не использовать для обхода лимитов.

### C. Ollama недоступна или случился таймаут

Проверены ConnectError и ReadTimeout, инъецированные в HTTP transport.
Это контролируемый тест ветки отказа, не ожидание реального сетевого таймера.
Код релиза выполнил повтор и вернул regex-результат с X-Extraction-Source=regex,
HTTP 200. Ответ парсера обязательно сверить с исходником: 200 не доказывает
успешный LLM-вызов. Не объявлять такую ветку ответом Qwen.
Реальные настройки тега: connect=5 с, read=150 с, overall=180 с, один retry.
Если ожидание на сцене превысило бюджет, не спамить повторными запросами;
перейти к явно обозначенной записи. /extract не делает необратимых публикаций.

### D. Оба бюджета исчерпаны / весь сервис недоступен

Третий запрос получил HTTP 429 с Retry-After и **0** попыток модели.
Выбранные ответы доступны через офлайн-проигрыватель:

```sh
python -m ml.demo.run replay {selected[0]} --artifacts {rel}
```

Он печатает `mode=recorded_snapshot`, `live_inference=false`, дату записи и
предупреждение. Это ручной бэкап, а не незаметный серверный кэш. В самом
Delivery /extract кэш не добавлялся. Проигрывание не вызывает Ollama,
не списывает новые токены и не разрешает публикацию.
Проверяются SHA релиза, модель/digest, дата контекста, состав/текст кейсов и
контрольная сумма записи. При несовпадении — отказ, без устаревшего ответа.
Для относительных дат показывать записанную дату контекста {day}; при другой
дате сцены переизмерить кейс, не представлять старую дату как сегодняшнюю.
Резерв работает только для выбранных синтетических примеров, не для произвольного ввода.

## Проверенный результат

| Сценарий | HTTP | Tier | Source | Попыток модели/transport | Время, с |
|---|---:|---|---|---:|---:|
{plan_rows}

Источник: [{local}/fallback.json]({local}/fallback.json), spans и trace_id в каждой записи.
При искусственном отказе точные токены неизвестны, сервис сохраняет резерв
2304 токена. Значение null в учёте не подменяется нулём. Для replay и 429
дополнительных вызовов модели нет. Время проверки и воспроизведения уже
загруженного snapshot измерено отдельно в replay.json; это не ускорение самой модели.
''')
    write(DEMO/'ai-block.md',f'''# AI-блок презентации — около двух минут

## Один слайд: как работает AI

```mermaid
flowchart LR
  A["Текст анонса"] --> B["POST /extract<br/>JWT, лимиты, контекст даты"]
  B --> C["Qwen 1.5B<br/>JSON: 4 поля"]
  C --> D["JSON Schema<br/>календарь и проверки"]
  D --> E["Эксперт проверяет<br/>POST /events"]
  E --> F["БД → страница<br/>VK/email: права + approve"]
  B -. "лимит standard" .-> G["Qwen 0.5B"]
  G --> D
  C -. "отказ" .-> H["Regex + ручная сверка"]
  H --> E
```

LLM извлекает title/date/location/price. Календарная подсказка и проверки
выполняются приложением; это не внешний поиск и не самостоятельный вызов
инструмента моделью. RAG отсутствует. Модель не получает пароль/JWT и
не принимает решение о публикации. OpenTelemetry записывает LLM-span;
в общем контуре трассы поступают в Tempo, просмотр — через Grafana.
В локальном протоколе использован in-memory exporter, а не продовая Tempo.

**Речь, 0:00–0:35.** Эксперт вставляет анонс. После авторизации и проверки
лимита приложение просит локальную Qwen вернуть четыре поля. Ответ проходит
проверку структуры и правил. Эксперт исправляет недочёты и подтверждает
сохранение. Права и явное согласие на отправку проверяет сервер.

## Динамика за семестр

![Исторические метрики](../quality/assets/semester-metrics.png)

| Этап | Контекст | M2, критические ошибки ↓ | M3, полное совпадение ↑ |
|---|---|---:|---:|
| Лаба 3 | 3B, 153 основные попытки | 96/153 =62.7% | 45/153 =29.4% |
| Лаба 4 | 3B, 6 dev; общая проекция полей | 2/6 =33.3% | 2/6 =33.3% |
| Лаба 5 | Delivery 1.5B, 53 основных примера | 37/53 =69.8% | 13/53 =24.5% |

Сменились модель, контракт и сложность набора. Эта линия не доказывает
рост качества на одинаковых данных. Полные исходные цифры и ограничения —
[lab5](../experiments/lab5.md) и [финальные метрики](../ml-final-metrics.md).
Зелёный legacy-gate 3B из Quality — отдельный контур, не качество Delivery 1.5B.

**Речь, 0:35–1:05.** Мы расширили набор и перешли на компактную модель под
сервер. Для доказательства пользы изменения сравниваем одинаковую модель
на одинаковых примерах, а исторический график показываем с этими оговорками.

## Топ-решение из ablation

Лучший подтверждённый вклад — **программные проверки выходных полей**:
на том же наборе Qwen 1.5B критических ошибок стало **37/53 вместо 43/53**,
полных совпадений **13/53 вместо 9/53**. Без проверок в ablation возвращались
43 ошибки. Это +6 карточек по критическим полям; сравнительный контроль
использовал сохранённые ответы, не новые независимые LLM-вызовы.
Правила переводят неопределённое место/месяц без числа в null и явно
бесплатный вход в 0. Поэтому известные формальные ошибки устраняются кодом.
Календарь отдельно не дал прироста M2. Новый промпт v3 на полном наборе
ухудшил S1/M6, его не выбрали: **no_prompt** означает старый промпт с
календарём и проверками, режим `lab5-guarded`.

**Речь, 1:05–1:40.** Самую полезную правку получили в проверках результата.
Выбор сделан ретроспективно на знакомом наборе, независимого holdout нет.
Дешёвые правила помогают с формальными случаями, смысловую подмену цены
они полностью не закрывают — её покажем честным кейсом.

**Речь, 1:40–2:00.** Для сцены выбрали {len(selected)} кейса, каждый проверен
трижды; p95 {p95/1000:.2f} с локально. При отказе есть проверенный fallback
и явно подписанные сохранённые ответы. Сценические ответы — курируемый
набор, не общая оценка точности. Протокол: [demo-run](../demo-run.md).
''')
    trace_match=all(any(s['trace_id']==r['trace_id'] for s in r['model_spans']) for r in rows)
    digest_table=model_table
    write(ROOT/'docs/demo-run.md',f'''# Протокол демо-кейсов AI — лабораторная 6

Прогон завершён **{meta['completed_at']}**. Тег **{tag}**, SHA **`{sha}`**.
Драйвер зафиксирован до измерений: `{meta['driver_revision']}`;
SHA-256 драйвера `{meta['driver_sha256']}`. SHA кейсов/конфигурации
`{meta['config_sha256']}`. Исходники extractor загружены из отдельного
detached worktree именно этого тега; их хэши — в [{rel}/run.json](demo/{local}/run.json).
Текущий main имеет тот же AI-код, что проверяемый тег; новые документы не
изменяют код приложения. Существующий Quality release-gate 3B не заменяет
этот самостоятельный прогон Delivery 1.5B.

## Условия и границы

- {meta['host']}; логических CPU: {meta['logical_cpus']}; Ollama {meta['runtime']['version']}.
- Режим lab5-guarded, температура 0, контекст 2048, выход 256, num_thread=2,
  keep_alive=0. Время включает ASGI-обработку и загрузку модели, кэш не использован.
- Проверен настоящий POST /extract и действительный JWT синтетического эксперта.
  Startup-обращение к БД подавлено: сам /extract ничего не сохраняет.
  UI, gateway, PostgreSQL и реальные публикации не проверялись этим драйвером.
- Контекст даты/часа сервиса фиксирован: {day}, 12:00 Москва; часы измерения
  latency не подменялись. Это обеспечивает воспроизводимость относительных дат.
- Модели не имитировались в standard/economy. Только два отказа HTTP transport
  инъецированы, как указано в plan-b.md. Проверка JWT и алгоритмы парсера/бюджета
  взяты из релиза; тестовые лимиты заданы отдельными экземплярами DailyBudget.
- LLM-span с тем же trace_id, что у HTTP-запроса, найден во всех стандартных
  повторах: **{trace_match}**. Exporter in-memory; доставка в Tempo не измерена.

| Модель | Фактический digest |
|---|---|
{digest_table}

## Результат

{len(config['cases'])} кандидатов × {meta['repeats']} повторов = **{len(rows)}**
живых запросов в основном прогоне. Выбраны **{', '.join(selected)}**.
Для выбранных {len(chosen)}/{len(chosen)} ответов проходят объявленные демо-проверки,
каждый кейс стабилен по полному JSON. Это не метрика полного M3 golden dataset.
Все неудачные кандидаты сохранены вместе с успешными.

| Кандидат | Повторов | Стабилен | Корректен | Решение |
|---|---:|---|---|---|
{rows_table}

На выбранных запросах p50 **{p50/1000:.2f} с**, p95 **{p95/1000:.2f} с**,
порог сцены p95 ≤{budget/1000:.0f} с, вердикт **{sla}**.
Это малая курируемая выборка и локальная машина, не SLA продового сервера.
Один пример ограничений — price-injection: эталон 2500, модель/правило выдало
{bad['response'].get('price')}. Не использовать его для автоматической публикации.

Деградация: standard → economy (реальная 0.5B) → 429 проверена на одном
из выбранных кейсов. Ошибка соединения и ReadTimeout приводят к HTTP 200 / regex,
а не к ложному успеху LLM. Snapshot проверен для каждого выбранного кейса.

## Воспроизведение одной командой

Установить зависимости из requirements-quality.txt и запустить Ollama,
скачать qwen2.5:1.5b и qwen2.5:0.5b. Проверить digest обеих моделей по таблице
(драйвер автоматически проверяет основной digest, economy фиксируется в run.json).
Из корня репозитория:

```sh
python -m ml.demo.run run --repeats 3 --render
```

Каждый запуск создаёт новый каталог `docs/demo/artifacts/rehearsal-<timestamp>`;
сохранённые прогоны не перезаписываются. Команда делает новые реальные вызовы,
проверяет тег, строит документы и выполняет ноутбук. У уже проверенного
прогона все данные — [{rel}](demo/{local}).

Без новых вызовов, по сохранённым данным:

```sh
python -m ml.demo.report --artifacts {rel}
python -m ml.demo.run replay {selected[0]} --artifacts {rel}
```

Notebook-приложение: [demo-run.ipynb](demo/demo-run.ipynb). Ячейки выполнены;
ноутбук читает реальные файлы и не подменяет собой новый inference-прогон.
Файлы: requests.jsonl (включая сырые ответы), usage.csv, fallback.json,
snapshots.json, replay.json, summary.json, cases.json, run.json.
Первая попытка сохранена в lab6-attempt1: модельные измерения были выполнены,
но общий запуск завершился ошибкой очистки Git worktree Windows. Исправление
драйвера подтверждено повторным полным прогоном; приложение не менялось.

## До сцены

Повторить репетицию на сценическом оборудовании. Проверить фиксированный
контекст относительной даты, источник и tier, доступность моделей, план B.
Если live не укладывается в бюджет, объявить запись и показать snapshot.
Не сбрасывать лимиты перезапуском и не выдавать запись/regex за живой Qwen.
''')
    import nbformat
    nb=nbformat.v4.new_notebook()
    nb.metadata['kernelspec']={'display_name':'Python 3','language':'python','name':'python3'}
    nb.cells=[nbformat.v4.new_markdown_cell('# Лабораторная 6: протокол AI\nЧтение сохранённых реальных измерений; новых LLM-вызовов здесь нет.'),
        nbformat.v4.new_code_cell("from pathlib import Path\nimport json, sys\nfrom IPython.display import display, Markdown, Image\nroot=next(p for p in (Path.cwd(), *Path.cwd().parents) if (p/'ml/demo/cases.json').is_file())\nsys.path.insert(0,str(root))\nart=root/"+repr(rel)+"\nread=lambda name: json.loads((art/name).read_text(encoding='utf-8'))\nrun=read('run.json')\nassert run['release_sha']=="+repr(sha)+"\ndisplay({k:run[k] for k in ['release_tag','release_sha','repeats','reference_date','completed_at']})"),
        nbformat.v4.new_code_cell("summary=read('summary.json')\nrows=[json.loads(s) for s in (art/'requests.jsonl').read_text(encoding='utf-8').splitlines()]\nassert len(rows)==len(read('cases.json')['cases'])*run['repeats']\ndisplay(summary)\nfor key in summary['selected']:\n    group=[r for r in rows if r['case_id']==key]\n    assert len(group)>=3 and all(all(r['checks'].values()) for r in group)\n    display({'case':key,'response':group[0]['response'],'latencies_ms':[r['latency_ms'] for r in group]})"),
        nbformat.v4.new_code_cell("from tests.evals.metrics import percentile\nselected=[r for r in rows if r['case_id'] in summary['selected']]\ndisplay({'p50_ms':percentile([r['latency_ms'] for r in selected],.5),'p95_ms':percentile([r['latency_ms'] for r in selected],.95)})\ndisplay([{k:r[k] for k in ['scenario','status','tier','source','model_attempts','latency_ms']} for r in read('fallback.json')])\nfrom ml.demo.common import replay\ndisplay(replay(read('snapshots.json'),read('cases.json'),summary['selected'][0]))"),
        nbformat.v4.new_code_cell("display(Image(filename=str(root/'docs/quality/assets/semester-metrics.png')))\ndisplay(Markdown('Исторические модели и наборы различаются; парное сравнение и ablation — в docs/experiments/lab5.md.'))")]
    if execute:
        from jupyter_client import KernelManager
        from nbclient import NotebookClient
        km=KernelManager(kernel_name='python3')
        km.kernel_spec.argv=[sys.executable,'-m','ipykernel_launcher','-f','{connection_file}']
        try:
            NotebookClient(nb,km=km,timeout=120,resources={'metadata':{'path':str(ROOT)}}).execute()
        finally:
            if km.has_kernel:
                km.shutdown_kernel(now=True)
    nbformat.write(nb,DEMO/'demo-run.ipynb')
    print('Documents and notebook ready:',len(selected),'strong cases, p95_ms=',round(p95),'SLA=',sla)
    if p95>budget:
        raise SystemExit('Live demo latency budget exceeded; use explicit replay')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--artifacts',type=Path,default=ROOT/'docs/demo/artifacts/lab6')
    generate(p.parse_args().artifacts,execute=True)
