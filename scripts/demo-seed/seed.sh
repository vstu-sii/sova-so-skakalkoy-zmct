#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ "${DEMO_SEED_ALLOW:-}" != "1" ]]; then
  echo "Отказ: сначала явно задайте DEMO_SEED_ALLOW=1."
  exit 1
fi
if [[ "${DEMO_SEED_CONFIRM:-}" != "I_UNDERSTAND_THIS_IS_NOT_PRODUCTION" ]]; then
  echo "Отказ: задайте DEMO_SEED_CONFIRM=I_UNDERSTAND_THIS_IS_NOT_PRODUCTION."
  exit 1
fi

if ! python -c "import sqlalchemy, psycopg2" >/dev/null 2>&1; then
  echo "Не найдены зависимости. Установите их командой:"
  echo "  python -m pip install 'SQLAlchemy>=2.0,<3' 'psycopg2-binary>=2.9,<3'"
  exit 1
fi

export DATABASE_URL="${DATABASE_URL:-postgresql://event_platform:changeme@localhost:5432/event_platform}"
python "${SCRIPT_DIR}/seed.py"
