"""Private subprocess entry point. stdin is a validated job, stdout PDF or a safe error."""

import json
import sys
from datetime import datetime

from app.core.config import Settings
from app.reports.models import ReportError
from app.reports.queries import FreshnessQuery, LocationQuery, MapQuery, StationQuery, WarningQuery

QUERIES = {
    "station": StationQuery,
    "location": LocationQuery,
    "map": MapQuery,
    "warning": WarningQuery,
    "freshness": FreshnessQuery,
}


def generate(job: dict) -> bytes:
    from app.reports.pdf import render_pdf

    settings = Settings(
        _env_file=None,
        cache_dir=job["cache_dir"],
        geometry_dir=job["geometry_dir"],
        database_url="sqlite:///" + job["db"],
        product_detail_cache_seconds=job["product_detail_cache_seconds"],
    )
    query = QUERIES[job["kind"]].model_validate(job["params"])
    now = datetime.fromisoformat(job["now"])
    if isinstance(query, StationQuery):
        from app.reports.station import build_station

        report = build_station(settings, query, now)
    else:
        from app.reports.briefings import build_briefing

        report = build_briefing(settings, query, now)
    return render_pdf(report)


def _offline(event: str, args: tuple) -> None:
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
        raise PermissionError("No network access from PDF workers")


def main() -> int:
    sys.addaudithook(_offline)
    if sys.platform == "linux":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2, 512 * 1024**2))
        resource.setrlimit(resource.RLIMIT_CPU, (6, 7))

    try:
        pdf = generate(json.load(sys.stdin.buffer))
    except ReportError as exc:
        print(json.dumps({"code": exc.code, "status": exc.status}))
        return 2
    sys.stdout.buffer.write(pdf)
    return 0


if __name__ == "__main__":
    sys.exit(main())
