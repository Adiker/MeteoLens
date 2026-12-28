import os
from collections import OrderedDict
from datetime import UTC, datetime
from functools import cached_property
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from typing import Any

from pydantic import BaseModel, Field, TypeAdapter

from app.core.observability import metrics
from app.normalization.models import NormalizedRecord

_RECORDS = TypeAdapter(tuple[NormalizedRecord, ...])


class CacheStatus(BaseModel):
    status: str
    last_success_at: datetime | None = None
    age_seconds: int | None = None
    record_count: int | None = None
    parser_warnings: list[str] = Field(default_factory=list)
    error: str | None = None


class CachedSourcePayload(BaseModel):
    source_key: str
    url: str | None = None
    retrieved_at: datetime
    raw_payload: Any = None
    normalized_payload: list[dict[str, Any]] = Field(default_factory=list)
    record_count: int = 0
    parser_warnings: list[str] = Field(default_factory=list)
    error: str | None = None

    @cached_property
    def records(self) -> tuple[NormalizedRecord, ...]:
        return _RECORDS.validate_python(self.normalized_payload)


# Keep one generation per file. Larger sources remain readable from disk.
_MAX_SNAPSHOTS = 8
_MAX_FILE_BYTES = 4 * 1024 * 1024
_snapshots: OrderedDict[Path, tuple[os.stat_result, CachedSourcePayload]] = OrderedDict()
_lock = Lock()


def _snapshot(path: Path) -> CachedSourcePayload | None:
    try:
        version = path.stat()
    except FileNotFoundError:
        return None
    if version.st_size > _MAX_FILE_BYTES:
        metrics.snapshot_reads.labels(result="bypass").inc()
        return CachedSourcePayload.model_validate_json(path.read_bytes())
    # Serialize cold loads so a burst doesn't parse the same snapshot repeatedly.
    with _lock:
        item = _snapshots.get(path)
        if item is not None:
            old, payload = item
            if (
                os.path.samestat(old, version)
                and old.st_mtime_ns == version.st_mtime_ns
                and old.st_ctime_ns == version.st_ctime_ns
                and old.st_size == version.st_size
            ):
                _snapshots.move_to_end(path)
                metrics.snapshot_reads.labels(result="hit").inc()
                return payload
        metrics.snapshot_reads.labels(result="miss").inc()
        with path.open("rb") as stream:
            version = os.fstat(stream.fileno())
            payload = CachedSourcePayload.model_validate_json(stream.read())
        if version.st_size <= _MAX_FILE_BYTES:
            _snapshots[path] = (version, payload)
            _snapshots.move_to_end(path)
            if len(_snapshots) > _MAX_SNAPSHOTS:
                _snapshots.popitem(last=False)
        return payload


class SourceCache:
    def __init__(self, cache_dir: Path) -> None:
        self.cache_dir = cache_dir

    def _path_for(self, source_key: str) -> Path:
        return self.cache_dir / f"{source_key}.json"

    def write_success(
        self,
        *,
        source_key: str,
        url: str,
        retrieved_at: datetime,
        raw_payload: Any,
        normalized_payload: list[dict[str, Any]],
        parser_warnings: list[str],
    ) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "source_key": source_key,
            "url": url,
            "retrieved_at": retrieved_at.isoformat(),
            "raw_payload": raw_payload,
            "normalized_payload": normalized_payload,
            "record_count": len(normalized_payload),
            "parser_warnings": parser_warnings,
            "error": None,
        }
        write_text_atomic(self._path_for(source_key), _json_dump(payload))

    def write_error(self, *, source_key: str, error: str) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = self._path_for(source_key)
        payload = _load_existing_success(cache_file)
        if payload is not None:
            payload["error"] = error
            payload["last_error_at"] = datetime.now(UTC).isoformat()
            write_text_atomic(cache_file, _json_dump(payload))
            return

        payload = {
            "source_key": source_key,
            "retrieved_at": datetime.now(UTC).isoformat(),
            "raw_payload": None,
            "normalized_payload": [],
            "record_count": 0,
            "parser_warnings": [],
            "error": error,
        }
        write_text_atomic(self._path_for(source_key), _json_dump(payload))

    def read(self, source_key: str) -> CachedSourcePayload | None:
        payload = _snapshot(self._path_for(source_key))
        return payload.model_copy(deep=True) if payload else None

    def snapshot(self, source_key: str) -> CachedSourcePayload | None:
        """Shared read-only snapshot. Copy before any request-specific enrichment."""
        return _snapshot(self._path_for(source_key))

    def status(self, source_key: str, *, ttl_seconds: int) -> CacheStatus:
        try:
            return self.snapshot_status(self.snapshot(source_key), ttl_seconds=ttl_seconds)
        except (OSError, ValueError, TypeError) as exc:
            return CacheStatus(status="invalid", error=str(exc))

    @staticmethod
    def snapshot_status(
        payload: CachedSourcePayload | None, *, ttl_seconds: int, now: datetime | None = None
    ) -> CacheStatus:
        if payload is None:
            return CacheStatus(status="empty")
        retrieved_at = payload.retrieved_at
        age = max(0, round(((now or datetime.now(UTC)) - retrieved_at).total_seconds()))
        has_success_payload = payload.raw_payload is not None
        status = "fresh" if age <= ttl_seconds and not payload.error else "stale"
        if payload.error:
            status = "stale" if has_success_payload else "error"

        return CacheStatus(
            status=status,
            last_success_at=retrieved_at if has_success_payload else None,
            age_seconds=age,
            record_count=payload.record_count,
            parser_warnings=payload.parser_warnings,
            error=payload.error,
        )


def write_text_atomic(path: Path, text: str) -> None:
    # Concurrent readers (API handlers, other workers) must never see a
    # truncated file, so write to a sibling temp file and atomically replace.
    tmp = NamedTemporaryFile(
        "w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    )
    try:
        with tmp:
            tmp.write(text)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp.name, path)
    except BaseException:
        Path(tmp.name).unlink(missing_ok=True)
        raise


def _json_dump(payload: dict[str, Any]) -> str:
    import json

    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def _json_load(path: Path) -> dict[str, Any]:
    import json

    return json.loads(path.read_text(encoding="utf-8"))


def _load_existing_success(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        payload = _json_load(path)
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(payload, dict) or payload.get("raw_payload") is None:
        return None
    return payload
