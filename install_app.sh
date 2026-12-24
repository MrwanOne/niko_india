#!/usr/bin/env bash
# ==============================================================================
# Niko Party — Universal Dynamic App Installer Shell Wrapper
# تشغيل سكربت التثبيت بدقة ديناميكية كاملة من أي مسار وفي أي بيئة
# ==============================================================================

# إيجاد المسار الحقيقي للسكربت حتى لو تم استدعاؤه عبر رابط رمزي (symlink) أو من مسار آخر
SOURCE="${BASH_SOURCE[0]}"
while [ -h "$SOURCE" ]; do
  DIR="$( cd -P "$( dirname "$SOURCE" )" >/dev/null 2>&1 && pwd )"
  SOURCE="$(readlink "$SOURCE")"
  [[ $SOURCE != /* ]] && SOURCE="$DIR/$SOURCE"
done
SCRIPT_DIR="$( cd -P "$( dirname "$SOURCE" )" >/dev/null 2>&1 && pwd )"

# التحقق من توفر بيئة بايثون 3
if command -v python3 &>/dev/null; then
    PY_BIN="python3"
elif command -v python &>/dev/null; then
    PY_BIN="python"
else
    echo "❌ خطأ: لم يتم العثور على بايثون (python3) على هذا النظام!"
    exit 1
fi

# تنفيذ السكربت مع تمرير المسار والمحددات بالكامل
exec "$PY_BIN" "$SCRIPT_DIR/install_app.py" "$@"
