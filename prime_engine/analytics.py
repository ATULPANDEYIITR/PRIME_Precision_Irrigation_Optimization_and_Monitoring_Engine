"""Historical run analytics derived only from persisted PRIME calculations."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from math import isfinite
import re
from typing import Any


ALLOWED_WINDOWS = frozenset({7, 14, 30})
RUN_TYPES = ("recommendation", "plan", "forecast")
STATUS_PATTERN = re.compile(r"[^a-zA-Z0-9_-]+")


def _record_date(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).date()


def _safe_status(value: Any) -> str:
    raw = str(value or "unknown").strip()[:64].lower()
    normalized = STATUS_PATTERN.sub("_", raw).strip("_")
    return normalized[:48] or "unknown"


def _safe_volume(value: Any) -> float:
    if isinstance(value, bool):
        return 0.0
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return numeric if isfinite(numeric) and numeric >= 0 else 0.0


def build_run_analytics(
    records: list[dict[str, Any]],
    days: int = 14,
    today: date | None = None,
) -> dict[str, Any]:
    """Build a date-bounded activity summary from at most 100 run summaries.

    The function deliberately reports the sample size and cap state. It does
    not imply that a 100-record sample represents the entire database.
    """
    if days not in ALLOWED_WINDOWS:
        raise ValueError("days must be 7, 14 or 30.")
    if not isinstance(records, list):
        raise ValueError("records must be a list.")

    end_date = today or datetime.now(timezone.utc).date()
    start_date = end_date - timedelta(days=days - 1)
    daily: dict[date, Counter[str]] = {
        start_date + timedelta(days=offset): Counter()
        for offset in range(days)
    }
    type_counts: Counter[str] = Counter()
    type_volumes: Counter[str] = Counter()
    status_counts: Counter[str] = Counter()
    valid_records: list[tuple[date, dict[str, Any]]] = []

    for record in records:
        if not isinstance(record, dict):
            continue
        run_type = record.get("run_type")
        if run_type not in RUN_TYPES:
            continue
        created_date = _record_date(record.get("created_at"))
        if created_date is None or not start_date <= created_date <= end_date:
            continue

        valid_records.append((created_date, record))
        type_counts[run_type] += 1
        type_volumes[run_type] += _safe_volume(record.get("volume_m3"))
        daily[created_date][run_type] += 1
        status_counts[_safe_status(record.get("status"))] += 1

    latest = None
    if valid_records:
        latest_record = max(
            valid_records,
            key=lambda item: (item[1].get("created_at", ""), item[1].get("id", "")),
        )[1]
        latest = {
            "id": latest_record.get("id"),
            "run_type": latest_record.get("run_type"),
            "created_at": latest_record.get("created_at"),
            "status": _safe_status(latest_record.get("status")),
            "volume_m3": _safe_volume(latest_record.get("volume_m3")),
        }

    daily_activity = []
    for day in sorted(daily):
        counts = daily[day]
        daily_activity.append({
            "date": day.isoformat(),
            "label": day.strftime("%d %b"),
            "recommendation": counts["recommendation"],
            "plan": counts["plan"],
            "forecast": counts["forecast"],
            "total": sum(counts.values()),
        })

    return {
        "window_days": days,
        "window_start": start_date.isoformat(),
        "window_end": end_date.isoformat(),
        "source": "persisted_run_history",
        "sample_limit": 100,
        "sampled_records": len(records),
        "sample_limit_reached": len(records) >= 100,
        "records_in_window": len(valid_records),
        "records_by_type": {
            run_type: {
                "count": type_counts[run_type],
                "estimated_volume_m3": round(type_volumes[run_type], 3),
            }
            for run_type in RUN_TYPES
        },
        "status_counts": [
            {"status": status, "count": count}
            for status, count in sorted(status_counts.items(), key=lambda item: (-item[1], item[0]))
        ],
        "daily_activity": daily_activity,
        "latest_run": latest,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
