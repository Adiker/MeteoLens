"""Offline mixed traffic. See docs/release/STAGE_26_PERFORMANCE.md."""

import argparse
import asyncio
import json
import resource
import time
from datetime import timedelta
from io import BytesIO
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
import pytest
from pypdf import PdfReader

from app.core.config import Settings
from app.db.engine import get_engine, reset_engine_cache
from app.main import create_app
from app.products.rendering import render_cache_path
from tests.grib_fixtures import encode_grib1_message
from tests.performance import BUDGETS, READS, N, benchmark_settings, seed_history
from tests.settings_helpers import apply_test_settings
from tests.test_product_rendering import _full_grid_values, _public_imgw_addrinfo, _seed_binary
from tests.test_products import _seed_product_detail

PRODUCT = "COSMO_HVD_00_00"
FRAME = "202606300000_202606300300_lfff00030000"
PDF = "reports/station.pdf?station_id=hydro:2&from=2026-01-01&to=2026-01-01&metric=flow"
PDF_P95_MS = 3000


def seed(settings: Settings) -> None:
    stamp, _ = seed_history(settings)
    # Keep Stage 25's hydro:1 workload intact. Add a second series at the report limit.
    db = get_engine()
    db.executemany(
        """INSERT INTO observation_history
        (station_id,station_name,station_type,source_key,metric,observed_at,
        retrieved_at,value,missing,unit,raw_field)
        VALUES ('hydro:2','S2','hydro','hydro','flow',?,?,?,?,'m³/s','przeplyw')""",
        (
            (
                (stamp + timedelta(minutes=i)).isoformat(),
                (stamp + timedelta(minutes=i + 5)).isoformat(),
                None if i % 50 == 49 else i / 10,
                i % 50 == 49,
            )
            for i in range(500)
        ),
    )
    db.commit()
    _seed_product_detail(settings.cache_dir, PRODUCT)
    _seed_binary(
        settings,
        PRODUCT,
        FRAME,
        encode_grib1_message(_full_grid_values() + 250, p1_hours=3, bits_per_value=16),
    )


async def exercise(
    client: httpx.AsyncClient, settings: Settings, *, with_pdf: bool, stress: bool
) -> list[str]:
    reads = ("map", "history", "aggregate", "export") if stress else ("map", "history")
    paths = {name: READS[name] for name in reads}
    paths["render"] = f"products/{PRODUCT}/render/{FRAME}?variable=t2m"
    if with_pdf:
        paths["pdf"] = PDF
    samples = {name: [] for name in paths}
    png = render_cache_path(settings, PRODUCT, FRAME, "t2m")

    async def request(name: str) -> httpx.Response:
        started = time.perf_counter()
        response = await client.get(paths[name])
        samples[name].append((time.perf_counter() - started) * 1000)
        response.raise_for_status()
        if name == "pdf":
            assert response.headers["content-type"] == "application/pdf"
            assert response.content.startswith(b"%PDF-")
        if name == "render":
            assert response.content.startswith(b"\x89PNG")
        return response

    for i in range(N + 1):
        # Remove only this fixture's PNG to force a new decode on every request.
        png.unlink(missing_ok=True)
        async with asyncio.TaskGroup() as group:
            if with_pdf:
                pdf = group.create_task(request("pdf"))
                # Start the read burst with a PDF already in flight.
                await asyncio.sleep(0.05)
                assert not pdf.done(), "Read burst missed the PDF request"
            for name in paths:
                if name != "pdf":
                    group.create_task(request(name))
        if i == 0:
            if with_pdf:
                content = pdf.result().content
                reader = PdfReader(BytesIO(content))
                assert len(reader.pages) > 4 and "IMGW-PIB" in reader.pages[0].extract_text()
                print("warmup_pdf_bytes", len(content), "pages", len(reader.pages))
            for timings in samples.values():
                timings.clear()

    failures = []
    for name, timings in samples.items():
        timings.sort()
        p95 = timings[ceil(0.95 * N) - 1]
        budget = PDF_P95_MS if name == "pdf" else BUDGETS[name][0]
        print(
            json.dumps(
                dict(
                    case=name,
                    n=N,
                    p50=round(timings[N // 2 - 1], 2),
                    p95=round(p95, 2),
                    budget_ms=budget,
                )
            )
        )
        if p95 > budget:
            failures.append(name)
    return failures


async def run(root: Path, *, with_pdf: bool, stress: bool, check: bool) -> None:
    settings = benchmark_settings(root)
    with (
        pytest.MonkeyPatch.context() as mp,
        patch("socket.getaddrinfo", _public_imgw_addrinfo),
        patch("app.products.rendering._download_binary", side_effect=AssertionError),
    ):
        apply_test_settings(mp, settings)
        app = create_app()
        try:
            async with (
                app.router.lifespan_context(app),
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://local/api/v1/"
                ) as client,
            ):
                seed(settings)
                failures = await exercise(client, settings, with_pdf=with_pdf, stress=stress)
        finally:
            reset_engine_cache()

    # Linux gives the largest reaped child's RSS. At most one PDF runs at a time.
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    child = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024
    print("api_peak_mib", round(peak, 1), "worker_peak_mib", round(child, 1))
    if peak + child > 512:
        failures.append("rss")
    if check and failures:
        raise SystemExit(f"Budget exceeded: {failures}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--without-pdf", action="store_true", help="Run the same burst without PDF")
    parser.add_argument("--stress", action="store_true", help="Add hourly history and GeoJSON")
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        asyncio.run(
            run(Path(folder), with_pdf=not args.without_pdf, stress=args.stress, check=args.check)
        )
