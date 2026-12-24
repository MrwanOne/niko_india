#!/usr/bin/env bash
# ==============================================================================
# Niko Party — Dashboard Shell Runner (FastAPI + WebSocket)
# تشغيل لوحة التحكم المركزية السريعة مع دعم النقل اللحظي عبر WebSocket
# ==============================================================================

SOURCE="${BASH_SOURCE[0]}"
while [ -h "$SOURCE" ]; do
  DIR="$( cd -P "$( dirname "$SOURCE" )" >/dev/null 2>&1 && pwd )"
  SOURCE="$(readlink "$SOURCE")"
  [[ $SOURCE != /* ]] && SOURCE="$DIR/$SOURCE"
done
SCRIPT_DIR="$( cd -P "$( dirname "$SOURCE" )" >/dev/null 2>&1 && pwd )"

cd "$SCRIPT_DIR"

# استخدام البيئة الافتراضية إذا كانت موجودة
if [ -f "$SCRIPT_DIR/.venv/bin/python" ]; then
    PY_BIN="$SCRIPT_DIR/.venv/bin/python"
elif command -v python3 &>/dev/null; then
    PY_BIN="python3"
elif command -v python &>/dev/null; then
    PY_BIN="python"
else
    echo "❌ خطأ: لم يتم العثور على بايثون (python3) على هذا النظام!"
    exit 1
fi

# FastAPI + WebSocket; reload is enabled for local development only.
exec "$PY_BIN" run_dashboard.py --reload "$@"
