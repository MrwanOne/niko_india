# ==============================================================================
# Niko Party — Dockerfile للوحة التحكم اللحظية (FastAPI + WebSocket)
# P5-2: حزمة التشغيل والنشر الدائم 24/7 على الـ VPS
#
# البناء:  docker build -t niko-dashboard .
# التشغيل: docker compose up -d   (انظر docker-compose.yml)
# الدليل الكامل: docs/deployment_vps.md
# ==============================================================================

FROM python:3.12-slim

# إخراج السجلات لحظياً في docker logs وعدم كتابة ملفات __pycache__ داخل الحاوية
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# ─── 1. نسخ المتطلبات وتثبيتها أولاً (طبقة مستقلة تستفيد من Docker Layer Cache) ──
COPY requirements.txt .
# ملاحظة: jinja2 تُستخدم لتجميع قوالب templates/ في src/api/main.py لكنها غير
# مذكورة في requirements.txt (يُمنع تعديله ضمن هذه المهمة)، لذا تُثبَّت هنا صراحةً.
RUN pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir "jinja2>=3.1"

# ─── 2. نسخ ملفات المشروع (يستثني .venv و logs/ و data/ و sessions/ ... عبر .dockerignore) ──
COPY . .

# ─── 3. مستخدم غير جذري (Non-root) منعاً لتصعيد الصلاحيات داخل الحاوية ─────────
# UID 1000: يجب أن تمتلك المجلدات/الملفات المثبتة (bind mounts) المعرف نفسه على
# المضيف حتى يتمكن التطبيق من الكتابة فيها (انظر ملاحظة chown في docs/deployment_vps.md)
RUN useradd --create-home --uid 1000 --shell /usr/sbin/nologin niko
USER niko

EXPOSE 5050

# ─── 4. فحص الصحة عبر urllib (صور slim لا تحتوي curl) ─────────────────────────
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:5050/api/logs', timeout=4).status == 200 else 1)"]

# ─── 5. التشغيل — بدون --reload في الإنتاج ─────────────────────────────────────
CMD ["python", "-m", "uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "5050"]
