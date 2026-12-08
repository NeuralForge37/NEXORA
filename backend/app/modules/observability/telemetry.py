"""Bounded in-memory HTTP telemetry ring-buffer and honest percentile calculator."""

from __future__ import annotations

import math
import threading
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any


@dataclass(frozen=True)
class RequestMetricSample:
    timestamp: datetime
    organization_id: str | None
    method: str
    route_template: str
    status_code: int
    latency_ms: float
    is_error: bool
    correlation_id: str


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(sorted_vals[int(k)], 2)
    return round(sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f), 2)


def compute_latency_stats(values: list[float]) -> dict[str, Any]:
    """Compute honest latency stats; returns None/UNAVAILABLE when sample size is insufficient."""
    n = len(values)
    if n == 0:
        return {
            "sample_count": 0,
            "avg_ms": None,
            "p50_ms": None,
            "p95_ms": None,
            "p99_ms": None,
            "provenance": "UNAVAILABLE",
            "note": "No latency samples recorded in the selected window.",
        }
    ordered = sorted(values)
    avg_val = round(sum(ordered) / n, 2)
    p50_val = _percentile(ordered, 50.0)
    if n < 5:
        return {
            "sample_count": n,
            "avg_ms": avg_val,
            "p50_ms": p50_val,
            "p95_ms": None,
            "p99_ms": None,
            "provenance": "CALCULATED",
            "note": f"p95/p99 require at least 5 samples (observed={n}).",
        }
    return {
        "sample_count": n,
        "avg_ms": avg_val,
        "p50_ms": p50_val,
        "p95_ms": _percentile(ordered, 95.0),
        "p99_ms": _percentile(ordered, 99.0),
        "provenance": "CALCULATED",
        "note": f"Computed from {n} measured samples.",
    }


class RequestTelemetryCollector:
    """Thread-safe bounded in-memory request telemetry store (zero PII, zero DB bloat)."""

    def __init__(self, max_samples: int = 2000) -> None:
        self._samples: deque[RequestMetricSample] = deque(maxlen=max_samples)
        self._lock = threading.Lock()

    def record(self, sample: RequestMetricSample) -> None:
        with self._lock:
            self._samples.append(sample)

    def clear(self) -> None:
        with self._lock:
            self._samples.clear()

    def query_org_samples(
        self, *, organization_id: str, window_hours: int = 24
    ) -> list[RequestMetricSample]:
        cutoff = datetime.now(UTC) - timedelta(hours=max(1, window_hours))
        with self._lock:
            return [
                s
                for s in self._samples
                if s.organization_id == organization_id and s.timestamp >= cutoff
            ]
