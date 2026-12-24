"""
src/api/routes/extractor.py — نقطة استخراج التوكن عبر ADB (port من dashboard.py Flask).
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from typing import Any, Dict

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.api.routes.logs import log_event
from src.utils.logger import logger

router = APIRouter(tags=["extractor"])


@router.post("/extract_token")
async def api_extract_token(request: Request) -> Dict[str, Any]:
    """تشغيل أداة استخراج التوكن والجلسة من الهاتف عبر ADB."""
    log_event("🚀 بدء استخراج التوكن من الهاتف المتصل عبر ADB...")
    logger.info("🚀 بدء استخراج التوكن من الهاتف المتصل عبر ADB...")
    try:
        script = os.path.join(_ROOT, "niko_token_extractor.py")
        proc = await asyncio.to_thread(
            subprocess.run,
            [sys.executable, script],
            capture_output=True,
            text=True,
            timeout=35,
            cwd=_ROOT,
        )
        output = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
        success = proc.returncode == 0 and ("تم استخراج" in output or "Token:" in output)
        log_event(f"نتيجة استخراج التوكن: كود الخروج={proc.returncode}")
        logger.info(f"نتيجة استخراج التوكن: كود الخروج={proc.returncode}")
        return {
            "success": success,
            "output": output,
            "code": proc.returncode,
        }
    except subprocess.TimeoutExpired:
        log_event("❌ انتهت مهلة استخراج التوكن (تأكد من استجابة الهاتف و ADB)")
        logger.warning("❌ انتهت مهلة استخراج التوكن (تأكد من استجابة الهاتف و ADB)")
        return JSONResponse(status_code=504, content={"success": False, "message": "انتهت مهلة العملية (Timeout)"})
    except Exception as e:
        log_event(f"❌ خطأ أثناء استخراج التوكن: {e}")
        logger.error(f"❌ خطأ أثناء استخراج التوكن: {e}")
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})
