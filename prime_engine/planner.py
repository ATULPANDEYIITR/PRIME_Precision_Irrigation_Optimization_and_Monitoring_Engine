"""Constraint-aware daily multi-zone irrigation planning.

The scheduler is a deterministic planning aid. It does not issue valve commands,
forecast weather, or model pipe-network hydraulics.
"""
from __future__ import annotations

import re
from math import fsum, isfinite
from typing import Any

from prime_engine.model import InputError, IrrigationInput, calculate_recommendation

ZONE_FIELDS = {
    "area_ha", "eto_mm_day", "crop_coefficient", "root_depth_m",
    "available_water_mm_m", "allowable_depletion_pct",
    "current_depletion_pct", "efficiency_pct", "effective_rain_mm",
}
ZONE_META_FIELDS = {"zone_id", "zone_name", "priority", "crop_name"}
PLAN_FIELDS = {
    "zones", "water_budget_m3", "pump_capacity_m3_per_hour",
    "operating_start_hour", "operating_hours",
}
MAX_ZONES = 30
ZONE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$")


def _number(payload: dict[str, Any], field: str, lower: float, upper: float) -> float:
    raw = payload[field]
    if isinstance(raw, bool):
        raise InputError(f"{field} must be a number.")
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise InputError(f"{field} must be a number.") from None
    if not isfinite(value) or not lower <= value <= upper:
        raise InputError(f"{field} must be between {lower:g} and {upper:g}.")
    return value


def _clock(hour: float) -> str:
    minutes = int(round(hour * 60))
    if minutes >= 1440:
        return "24:00"
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def calculate_multi_zone_plan(payload: Any) -> dict[str, Any]:
    """Rank and schedule zone recommendations within a daily water/pump budget.

    Priority is an explicit operator input: 5 is highest and 1 is lowest.
    Within equal priority, zones are ordered by estimated depletion percentage.
    Irrigation is only allocated where the existing 24-hour recommendation says
    that the management trigger is reached.
    """
    if not isinstance(payload, dict):
        raise InputError("Plan request must be a JSON object.")
    unknown = set(payload) - PLAN_FIELDS
    missing = PLAN_FIELDS - set(payload)
    if unknown:
        raise InputError(f"Unknown plan field(s): {', '.join(sorted(unknown))}.")
    if missing:
        raise InputError(f"Missing plan field(s): {', '.join(sorted(missing))}.")

    zones_payload = payload["zones"]
    if not isinstance(zones_payload, list) or not 1 <= len(zones_payload) <= MAX_ZONES:
        raise InputError(f"zones must contain between 1 and {MAX_ZONES} zone records.")

    water_budget = _number(payload, "water_budget_m3", 0.0, 1_000_000_000.0)
    pump_capacity = _number(payload, "pump_capacity_m3_per_hour", 0.1, 100_000.0)
    start_hour = _number(payload, "operating_start_hour", 0.0, 23.99)
    operating_hours = _number(payload, "operating_hours", 0.0, 24.0)
    if start_hour + operating_hours > 24.000001:
        raise InputError("The operating window must end by 24:00; overnight windows are not supported.")

    seen_ids: set[str] = set()
    prepared: list[dict[str, Any]] = []
    for index, zone_payload in enumerate(zones_payload, start=1):
        if not isinstance(zone_payload, dict):
            raise InputError(f"Zone {index} must be a JSON object.")
        allowed = ZONE_FIELDS | ZONE_META_FIELDS
        extra = set(zone_payload) - allowed
        if extra:
            raise InputError(f"Zone {index} has unknown field(s): {', '.join(sorted(extra))}.")
        zone_id = zone_payload.get("zone_id")
        zone_name = zone_payload.get("zone_name")
        priority = zone_payload.get("priority")
        if not isinstance(zone_id, str) or not ZONE_ID_PATTERN.fullmatch(zone_id):
            raise InputError(f"Zone {index} zone_id must be 1-40 letters, digits, underscores or hyphens.")
        if zone_id in seen_ids:
            raise InputError(f"Duplicate zone_id: {zone_id}.")
        seen_ids.add(zone_id)
        if not isinstance(zone_name, str) or not zone_name.strip() or len(zone_name.strip()) > 60:
            raise InputError(f"Zone {zone_id} zone_name must contain 1-60 characters.")
        if isinstance(priority, bool) or not isinstance(priority, int) or not 1 <= priority <= 5:
            raise InputError(f"Zone {zone_id} priority must be an integer from 1 to 5.")
        crop_name = zone_payload.get("crop_name", "Unspecified")
        if not isinstance(crop_name, str) or len(crop_name) > 50:
            raise InputError(f"Zone {zone_id} crop_name must be a string of at most 50 characters.")

        model_payload = {
            key: value for key, value in zone_payload.items()
            if key in ZONE_FIELDS or key == "crop_name"
        }
        inputs = IrrigationInput.from_payload(model_payload)
        recommendation = calculate_recommendation(inputs)
        prepared.append({
            "zone_id": zone_id,
            "zone_name": zone_name.strip(),
            "crop_name": crop_name,
            "priority": priority,
            "inputs": inputs,
            "recommendation": recommendation,
        })

    requested_volume = fsum(
        item["recommendation"].gross_volume_m3
        for item in prepared
        if item["recommendation"].status == "irrigate_now"
    )
    pump_window_capacity = pump_capacity * operating_hours
    schedulable_capacity = min(water_budget, pump_window_capacity)
    remaining_capacity = schedulable_capacity
    elapsed_hours = 0.0
    results_by_id: dict[str, dict[str, Any]] = {}
    schedule: list[dict[str, Any]] = []

    ranked = sorted(
        prepared,
        key=lambda item: (
            0 if item["recommendation"].status == "irrigate_now" else 1,
            -item["priority"],
            -item["recommendation"].projected_depletion_pct,
            item["zone_id"],
        ),
    )

    for item in ranked:
        recommendation = item["recommendation"]
        inputs = item["inputs"]
        required = recommendation.gross_volume_m3 if recommendation.status == "irrigate_now" else 0.0
        allocated = min(required, max(0.0, remaining_capacity))
        unallocated = max(0.0, required - allocated)
        duration = allocated / pump_capacity if allocated > 0.0 else 0.0
        if required <= 1e-9:
            zone_status = "monitor"
            start_time = end_time = None
        elif allocated <= 1e-9:
            zone_status = "deferred"
            start_time = end_time = None
        else:
            zone_status = "scheduled" if unallocated <= 1e-7 else "partially_scheduled"
            start_time = _clock(start_hour + elapsed_hours)
            end_time = _clock(start_hour + elapsed_hours + duration)
            schedule.append({
                "sequence": len(schedule) + 1,
                "zone_id": item["zone_id"],
                "zone_name": item["zone_name"],
                "priority": item["priority"],
                "status": zone_status,
                "start_time": start_time,
                "end_time": end_time,
                "duration_hours": round(duration, 3),
                "allocated_volume_m3": round(allocated, 2),
                "requested_volume_m3": round(required, 2),
                "unallocated_volume_m3": round(unallocated, 2),
            })
            elapsed_hours += duration
            remaining_capacity = max(0.0, remaining_capacity - allocated)

        gross_depth = allocated / (inputs.area_ha * 10.0) if allocated > 0.0 else 0.0
        net_depth = gross_depth * inputs.efficiency_pct / 100.0
        results_by_id[item["zone_id"]] = {
            "zone_id": item["zone_id"],
            "zone_name": item["zone_name"],
            "crop_name": item["crop_name"],
            "priority": item["priority"],
            "plan_status": zone_status,
            "requested_volume_m3": round(required, 2),
            "allocated_volume_m3": round(allocated, 2),
            "unallocated_volume_m3": round(unallocated, 2),
            "allocated_gross_depth_mm": round(gross_depth, 2),
            "estimated_net_depth_mm": round(net_depth, 2),
            "duration_hours": round(duration, 3),
            "start_time": start_time,
            "end_time": end_time,
            "recommendation": recommendation.to_dict(),
        }

    scheduled_volume = fsum(item["allocated_volume_m3"] for item in schedule)
    unallocated_volume = max(0.0, requested_volume - scheduled_volume)
    if requested_volume <= 1e-9:
        plan_status = "no_irrigation_required"
        message = "No zone has reached its configured 24-hour irrigation trigger."
    elif unallocated_volume <= 1e-7:
        plan_status = "fully_scheduled"
        message = "All triggered zones fit within the stated water budget and pump operating window."
    else:
        plan_status = "constrained"
        message = "The daily water budget or pump operating window is insufficient for every triggered zone."

    return {
        "plan_status": plan_status,
        "message": message,
        "zone_count": len(prepared),
        "triggered_zone_count": sum(
            1 for item in prepared if item["recommendation"].status == "irrigate_now"
        ),
        "scheduled_zone_count": len(schedule),
        "requested_volume_m3": round(requested_volume, 2),
        "scheduled_volume_m3": round(scheduled_volume, 2),
        "unallocated_volume_m3": round(unallocated_volume, 2),
        "water_budget_m3": round(water_budget, 2),
        "pump_window_capacity_m3": round(pump_window_capacity, 2),
        "schedulable_capacity_m3": round(schedulable_capacity, 2),
        "capacity_utilization_pct": round(
            scheduled_volume / schedulable_capacity * 100.0, 1
        ) if schedulable_capacity > 0.0 else 0.0,
        "operating_window": {
            "start_time": _clock(start_hour),
            "end_time": _clock(start_hour + operating_hours),
            "operating_hours": round(operating_hours, 2),
            "pump_capacity_m3_per_hour": round(pump_capacity, 2),
        },
        "schedule": schedule,
        "zones": [results_by_id[item["zone_id"]] for item in prepared],
        "assumptions": [
            "Only zones whose 24-hour recommendation reaches the selected trigger are scheduled.",
            "Priority is operator-defined: 5 is highest; ties are resolved by projected depletion, then zone ID.",
            "One shared pump is assumed to run at a constant stated flow rate.",
            "The schedule is sequential and does not model pipe hydraulics, pressure, distribution uniformity or concurrent pumps.",
            "Allocated gross volume is converted to estimated depth using field area; net depth applies the stated field efficiency.",
            "No future weather, rainfall or crop-stage forecast is included.",
            "This is a planning proposal, not an automatic irrigation-controller command.",
        ],
    }
