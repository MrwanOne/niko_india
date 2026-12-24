"""
src/api/routes/process.py — تشغيل وإيقاف المنسق وبوت الحقائب (port من dashboard.py Flask).
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import threading
from typing import Any, Dict, Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from config.settings import get
from src.api.routes.logs import log_event
from src.utils.logger import logger

router = APIRouter(tags=["process"])

_STATUS_EVENT_ENV = "NIKO_COORDINATOR_STATUS_EVENT"
_STATUS_READY = "NIKO_COORDINATOR_STATUS=READY"
_STATUS_FAILED = "NIKO_COORDINATOR_STATUS=FAILED"

_active_process: Optional[subprocess.Popen] = None
_active_proc_type: Optional[str] = None
_last_process_type: Optional[str] = None
_last_exit_code: Optional[int] = None
_proc_lock = threading.Lock()


def _terminate_locked() -> str:
    """إنهاء العملية الفرعية الجارية (يجب استدعاؤها مع الإمساك بالقفل)."""
    global _active_process, _active_proc_type, _last_process_type, _last_exit_code
    process = _active_process
    if process is None:
        _active_proc_type = None
        return "لا توجد عملية تعمل حالياً"

    exit_code = process.poll()
    if exit_code is None:
        try:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
            exit_code = process.returncode
        except Exception as e:
            logger.error(f"خطأ أثناء إيقاف العملية: {e}")
            raise

    _last_process_type = _active_proc_type
    _last_exit_code = exit_code if isinstance(exit_code, int) else None
    _active_process = None
    _active_proc_type = None
    return "تم إيقاف العملية بنجاح"


def shutdown_active_process() -> None:
    """إيقاف العملية الفرعية عند إغلاق اللوحة (دالة حاجبة — تُستدعى عبر to_thread)."""
    with _proc_lock:
        if _active_process is not None and _active_process.poll() is None:
            log_event(f"🛑 إنهاء {_active_proc_type} مع إغلاق لوحة التحكم...")
        _terminate_locked()


@router.post("/process/start")
async def api_process_start(request: Request) -> Dict[str, Any]:
    """تشغيل المنسق العام أو بوت الحقائب في الخلفية."""
    global _active_process, _active_proc_type, _last_process_type, _last_exit_code

    payload = await request.json()
    proc_type = str(payload.get("type", "coordinator"))
    room_id = str(payload.get("room_id", "")).strip()

    readiness_event = threading.Event()
    readiness_state: Dict[str, str] = {}
    child_env = os.environ.copy()
    process_type_label = ""

    with _proc_lock:
        if _active_process is not None and _active_process.poll() is None:
            return JSONResponse(
                status_code=400,
                content={"success": False, "message": f"هناك عملية تعمل بالفعل ({_active_proc_type})"},
            )

        cmd = [sys.executable, "-u"]
        if proc_type == "coordinator":
            cmd.append(os.path.join(_ROOT, "run_coordinator_v4.py"))
            process_type_label = "المنسق العام (Coordinator V4)"
            _active_proc_type = process_type_label
            child_env[_STATUS_EVENT_ENV] = "1"
        elif proc_type == "lucky_bag":
            if not room_id:
                return JSONResponse(status_code=400, content={"success": False, "message": "يرجى تحديد رقم الغرفة"})
            cmd.extend([os.path.join(_ROOT, "niko_lucky_bag.py"), room_id])
            process_type_label = f"بوت الغرفة ({room_id})"
            _active_proc_type = process_type_label
        else:
            return JSONResponse(status_code=400, content={"success": False, "message": "نوع العملية غير معروف"})

        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                cwd=_ROOT,
                env=child_env,
            )
        except Exception as e:
            _active_process = None
            _active_proc_type = None
            log_event(f"❌ فشل تشغيل العملية: {e}")
            logger.error(f"فشل تشغيل العملية: {e}")
            return JSONResponse(status_code=500, content={"success": False, "message": str(e)})

        _active_process = process
        _last_process_type = None
        _last_exit_code = None

        def reader_thread(p: subprocess.Popen) -> None:
            """قراءة مخرجات العملية الفرعية وتغذية السجلات ومؤشر الجاهزية."""
            if p.stdout is None:
                return
            for line in p.stdout:
                clean_line = line.strip()
                if clean_line == _STATUS_READY:
                    readiness_state["status"] = "ready"
                    readiness_event.set()
                    continue
                if clean_line == _STATUS_FAILED:
                    readiness_state["status"] = "failed"
                    readiness_event.set()
                    continue
                if clean_line:
                    log_event(clean_line)
                    logger.info(clean_line)

        t = threading.Thread(target=reader_thread, args=(process,), daemon=True)
        t.start()

        log_event(f"▶ تم إنشاء عملية {process_type_label} (PID: {process.pid})")
        logger.info(f"تم إنشاء عملية {process_type_label} (PID: {process.pid})")

    if proc_type != "coordinator":
        log_event(f"✅ تم تشغيل {process_type_label} (PID: {process.pid})")
        return {"success": True, "type": process_type_label, "pid": process.pid}

    startup_timeout = float(get("dashboard.coordinator_startup_timeout_s", 60))
    await asyncio.to_thread(readiness_event.wait, startup_timeout)
    readiness = readiness_state.get("status")
    if readiness == "ready":
        log_event(f"✅ أصبحت {process_type_label} جاهزة (PID: {process.pid})")
        logger.info(f"اكتملت جاهزية {process_type_label} (PID: {process.pid})")
        return {"success": True, "type": process_type_label, "pid": process.pid}

    exit_code = process.poll()
    if readiness == "failed":
        message = "فشلت تهيئة Coordinator V4"
        try:
            exit_code = await asyncio.to_thread(process.wait, 1.0)
        except subprocess.TimeoutExpired:
            process.terminate()
    elif exit_code is not None:
        message = "انتهت عملية Coordinator V4 قبل إكمال التهيئة"
    else:
        message = "انتهت مهلة جاهزية Coordinator V4"

    if exit_code is None and process.poll() is None:
        process.terminate()
        try:
            exit_code = await asyncio.to_thread(process.wait, 3.0)
        except subprocess.TimeoutExpired:
            process.kill()
            exit_code = process.poll()

    with _proc_lock:
        if _active_process is process:
            _last_process_type = process_type_label
            _last_exit_code = exit_code if isinstance(exit_code, int) else None
            _active_process = None
            _active_proc_type = None

    log_event(f"❌ {message}")
    logger.error(f"{message}; returncode={exit_code}")
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "message": message,
            "returncode": exit_code if isinstance(exit_code, int) else None,
        },
    )


@router.post("/process/stop")
async def api_process_stop() -> Dict[str, Any]:
    """إيقاف العملية الحالية الجارية."""
    global _active_process, _active_proc_type, _last_process_type, _last_exit_code

    with _proc_lock:
        if _active_process is None:
            _active_proc_type = None
            return {"success": True, "message": "لا توجد عملية تعمل حالياً"}

        exit_code = _active_process.poll()
        if exit_code is not None:
            _last_process_type = _active_proc_type
            _last_exit_code = exit_code if isinstance(exit_code, int) else None
            _active_process = None
            _active_proc_type = None
            return {"success": True, "message": "لا توجد عملية تعمل حالياً"}

        try:
            proc_type_label = _active_proc_type
            message = _terminate_locked()
            log_event(f"⏹ تم إيقاف العملية ({proc_type_label}) بنجاح.")
            logger.info(f"⏹ تم إيقاف العملية ({proc_type_label}) بنجاح.")
            return {"success": True, "message": message}
        except Exception as e:
            log_event(f"❌ خطأ أثناء إيقاف العملية: {e}")
            logger.error(f"خطأ أثناء إيقاف العملية: {e}")
            return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


def get_process_status() -> Dict[str, Any]:
    """Return a snapshot of the child process owned by this Dashboard process."""
    with _proc_lock:
        process = _active_process
        if process is None:
            return {
                "success": True,
                "running": False,
                "type": _last_process_type,
                "pid": None,
                "returncode": _last_exit_code,
                "scope": "dashboard",
            }

        exit_code = process.poll()
        running = exit_code is None
        return {
            "success": True,
            "running": running,
            "type": _active_proc_type,
            "pid": process.pid,
            "returncode": None if running else (exit_code if isinstance(exit_code, int) else None),
            "scope": "dashboard",
        }


@router.get("/process/status")
async def api_process_status() -> Dict[str, Any]:
    """جلب حالة العملية الحالية."""
    return get_process_status()
