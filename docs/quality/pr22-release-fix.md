# Исправление PR 22 и релизный gate, 10.12.2026

Исходная ветка 8d4b8df отставала от main и не содержала зависимости PyJWT,
поэтому CI падал ещё при сборе tests/test_release_security.py. Вложенная
git-ссылка sova-so-skakalkoy-zmct не имела .gitmodules и удалена из индекса.

В ветку включён актуальный main с исправлениями AI из PR21; сохранены
JWT, проверка владельца и approved=true перед VK/SMTP. Конфликты UC
разрешены с отказом 401 для неавторизованной отправки и реалистичным
текстом положительного извлечения. Все зависимости CI устанавливаются
через requirements-quality.txt до загрузки тестов и агрегатора.

Release Quality вызывает тот же полный Quality Gates, но передаёт
неизменяемый тег во все checkout. Две части датасета исполняются параллельно
на разных runner, затем release_pack проверяет SHA исходников, входы,
модель, отсутствие пропусков и дублей и прежние пороги. В артефакте
release-quality-evidence сохраняются все 55 ответов, токены, метрики,
JUnit и release.json с точным тегом/SHA. Вердикт относится к коду тега,
а не к текущему main. Деплой в production выполняется по релизному тегу
(`.github/workflows/deploy.yml`).

Старый v1.0.0-demo не перемещается и остаётся исторической красной версией.
Новый кандидат — v1.0.1-quality. После реального успешного CI команда
accept_release проверяет живые checks и добавляет доказательства в отчёт:

```sh
python -m tests.evals.accept_release --tag v1.0.1-quality --repo vstu-sii/sova-so-skakalkoy-zmct --results docs/quality/reports/lab5-new-release
```

Само наличие этого документа не является заявлением о зелёном релизе:
источники результата — final-quality-report.md и lab5-green-release.json.
QS4-03/QS4-04 разобраны в acceptance-debt.md; остающиеся риски не скрыты.
