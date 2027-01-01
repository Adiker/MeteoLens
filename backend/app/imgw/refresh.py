import asyncio
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from app.core.logging import log_source_fetch
from app.core.observability import metrics
from app.imgw.cache import SourceCache
from app.imgw.client import ImgwClient
from app.imgw.parsers import parse_source
from app.imgw.sources import SOURCE_DEFINITIONS, SourceDefinition
from app.normalization.models import SourceMetadata


@dataclass(frozen=True)
class SourceRefreshResult:
    source_key: str
    status: str
    record_count: int = 0
    parser_warnings: list[str] = field(default_factory=list)
    error: str | None = None


async def refresh_source(
    *,
    source: SourceDefinition,
    client: ImgwClient,
    cache: SourceCache,
) -> SourceRefreshResult:
    started = time.perf_counter()
    stage = "fetch"
    try:
        fetch = await client.fetch_json(source)
        stage = "parse"

        def store_snapshot() -> SourceRefreshResult:
            nonlocal stage
            metadata = SourceMetadata(
                source_key=source.key,
                url=fetch.url,
                retrieved_at=fetch.retrieved_at,
            )
            parse_result = parse_source(source.key, fetch.payload, metadata)
            normalized_payload = [record.model_dump(mode="json") for record in parse_result.records]
            cache.write_success(
                source_key=source.key,
                url=fetch.url,
                retrieved_at=fetch.retrieved_at,
                raw_payload=fetch.payload,
                normalized_payload=normalized_payload,
                parser_warnings=parse_result.warnings,
            )
            from app.normalization.models import Station, Warning
            from app.services.observation_history import persist_stations
            from app.services.warning_history import persist_warning_snapshot

            stage = "persist"
            stations = [r for r in parse_result.records if isinstance(r, Station)]
            if stations:
                persist_stations(stations)
            warning_records = [
                record for record in parse_result.records if isinstance(record, Warning)
            ]
            if source.key in {"warningsmeteo", "warningshydro"}:
                history_result = persist_warning_snapshot(
                    warning_records,
                    source_key=source.key,
                    retrieved_at=fetch.retrieved_at,
                    parser_warnings=parse_result.warnings,
                )
                metrics.warning_history_snapshots.labels(
                    source_key=source.key,
                    completeness=history_result.completeness,
                ).inc()
                metrics.warning_history_versions.labels(source_key=source.key).inc(
                    history_result.versions_created
                )
                for change_kind, count in history_result.event_kind_counts.items():
                    metrics.warning_history_events.labels(
                        source_key=source.key,
                        change_kind=change_kind,
                    ).inc(count)
                metrics.warning_history_conflicts.labels(source_key=source.key).inc(
                    history_result.conflicting_duplicates
                )
            return SourceRefreshResult(
                source_key=source.key,
                status="success",
                record_count=len(normalized_payload),
                parser_warnings=parse_result.warnings,
            )

        result = await asyncio.to_thread(store_snapshot)
        log_source_fetch(
            source_key=source.key,
            url=fetch.url,
            status="success",
            retrieved_at=fetch.retrieved_at.isoformat(),
            record_count=result.record_count,
            parser_warning_count=len(result.parser_warnings),
        )
        metrics.source_refreshes.labels(
            source_key=source.key, status="success", stage="complete"
        ).inc()
        metrics.source_refresh_duration.labels(source_key=source.key, status="success").observe(
            time.perf_counter() - started
        )
        return result
    except Exception as exc:
        error = str(exc) or type(exc).__name__
        try:
            await asyncio.to_thread(cache.write_error, source_key=source.key, error=error)
        except OSError as write_error:
            error = f"{error}. Failed to persist source error: {write_error}"
        if source.key in {"warningsmeteo", "warningshydro"}:
            metrics.warning_history_snapshots.labels(
                source_key=source.key,
                completeness="error",
            ).inc()
        log_source_fetch(
            source_key=source.key,
            url=source.url(client.base_url),
            status="error",
            retrieved_at=datetime.now(UTC).isoformat(),
            error=error,
        )
        metrics.source_refreshes.labels(source_key=source.key, status="error", stage=stage).inc()
        metrics.source_refresh_duration.labels(source_key=source.key, status="error").observe(
            time.perf_counter() - started
        )
        return SourceRefreshResult(source_key=source.key, status="error", error=error)


async def refresh_sources(
    *,
    base_url: str,
    cache_dir: Path,
    sources: Sequence[SourceDefinition] = SOURCE_DEFINITIONS,
    timeout_seconds: float = 20.0,
    max_retries: int = 2,
    retry_delay_seconds: float = 0.25,
) -> list[SourceRefreshResult]:
    cache = SourceCache(cache_dir)
    client = ImgwClient(
        base_url=base_url,
        timeout_seconds=timeout_seconds,
        max_retries=max_retries,
        retry_delay_seconds=retry_delay_seconds,
    )
    return list(
        await asyncio.gather(
            *(refresh_source(source=source, client=client, cache=cache) for source in sources)
        )
    )
