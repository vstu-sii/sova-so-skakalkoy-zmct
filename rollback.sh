#!/bin/bash
# Скрипт отката на предыдущую версию
# Использование: ./rollback.sh

echo "🔄 Откат на предыдущий коммит..."
cd /workspace/event-platform || cd /путь/до/проекта/event-platform

# Откатываемся на указанный релизный тег/ref (по умолчанию на предыдущий коммит)
TARGET_REF="${1:-HEAD~1}"
git fetch origin --tags --force
git checkout "$TARGET_REF"

# Пересобираем и перезапускаем
docker compose -f compose.dev.yml up -d --build

echo "✅ Откат завершен. Текущая версия:"
git log --oneline -1