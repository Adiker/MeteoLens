"""One disposable, cancellable renderer. No shell, temp files or inherited app secrets."""

import asyncio
import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

from anyio import CancelScope
from fastapi import Request

from app.core.config import Settings
from app.db.engine import database_path_from_url
from app.reports.models import MAX_PDF_BYTES, ReportError, ReportKind
from app.reports.queries import ReportQuery

DEADLINE = 8.0
logger = logging.getLogger(__name__)


async def _disconnect(request: Request) -> None:
    while (await request.receive())["type"] != "http.disconnect":
        pass


async def run_report(
    request: Request, settings: Settings, kind: ReportKind, query: ReportQuery
) -> bytes:
    # All paths originate in server configuration. The child has no access to
    # the parent's connections or settings object (which may hold an admin token).
    job = json.dumps(
        {
            "kind": kind,
            "params": query.model_dump(mode="json", by_alias=True),
            "now": datetime.now(UTC).isoformat(),
            "cache_dir": str(settings.cache_dir.absolute()),
            "geometry_dir": str(settings.geometry_dir.absolute()),
            "db": str(database_path_from_url(settings.database_url).absolute()),
            "product_detail_cache_seconds": settings.product_detail_cache_seconds,
        }
    ).encode()
    try:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-B",
            "-m",
            "app.reports.worker",
            cwd=Path(__file__).resolve().parents[2],
            env={"OPENBLAS_NUM_THREADS": "1", "PYTHONUTF8": "1"},
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
    except OSError as exc:
        raise ReportError("report_failed", 503) from exc
    result = asyncio.create_task(process.communicate(job))
    disconnected = asyncio.create_task(_disconnect(request))
    try:
        done, _ = await asyncio.wait(
            {result, disconnected}, timeout=DEADLINE, return_when=asyncio.FIRST_COMPLETED
        )
        if disconnected in done:
            raise ReportError("report_cancelled", 499)
        if result not in done:
            raise ReportError("report_timeout", 504)
        data, _ = result.result()
        if process.returncode == 2 and data.startswith(b"{"):
            error = json.loads(data)
            raise ReportError(error["code"], error["status"])
        if process.returncode or not data.startswith(b"%PDF-"):
            logger.error("PDF worker failed (exit %s)", process.returncode)
            raise ReportError("report_failed", 503)
        if len(data) > MAX_PDF_BYTES:
            raise ReportError("report_limit")
        return data
    finally:
        disconnected.cancel()
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
        # Keep draining stdout so a child killed during transfer cannot block wait().
        with CancelScope(shield=True):
            await asyncio.gather(result, disconnected, return_exceptions=True)
            await process.wait()
