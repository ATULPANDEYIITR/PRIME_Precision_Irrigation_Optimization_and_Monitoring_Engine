"""Seven-day, multi-zone root-zone water-balance projection.

All weather values are operator-supplied scenario inputs. This module does not
retrieve forecasts or infer measurements from sensors.
"""
from __future__ import annotations

from math import fsum, isfinite
from typing import Any

from prime_engine.model import InputError

MAX_ZONES = 30
FORECAST_DAYS = 7
STAGES = {"initial", "development", "mid_season", "late_season", "harvest", "unknown"}
ZONE_REQUIRED = {
    "zone_id", "zone_name", "area_ha", "crop_coefficient", "root_depth_m",
    "available_water_mm_m", "allowable_depletion_pct", "current_depletion_pct",
    "efficiency_pct",
}
ZONE_OPTIONAL = {
    "crop_name", "priority", "crop_stage", "stage_change_day",
    "next_crop_stage", "next_crop_coefficient",
}
WEATHER_FIELDS = {"day_index", "eto_mm_day", "effective_rain_mm"}


def _number(value: Any, field: str, lower: float, upper: float) -> float:
    if isinstance(value, bool):
        raise InputError(f"{field} must be a number.")
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise InputError(f"{field} must be a number.") from None
    if not isfinite(result) or not lower <= result <= upper:
        raise InputError(f"{field} must be between {lower:g} and {upper:g}.")
    return result


def _integer(value: Any, field: str, lower: int, upper: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not lower <= value <= upper:
        raise InputError(f"{field} must be an integer from {lower} to {upper}.")
    return value


def _stage(value: Any, field: str) -> str:
    if not isinstance(value, str) or value not in STAGES:
        raise InputError(f"{field} must be one of: {', '.join(sorted(STAGES))}.")
    return value


def calculate_seven_day_forecast(payload: Any) -> dict[str, Any]:
    """Project up to 30 zones across seven supplied daily weather scenarios.

    The model simulates a no-irrigation trajectory. If a zone is already above
    its configured trigger, its first trigger day is 0 (Now). Otherwise, the
    first future day crossing the threshold is reported with a refill estimate.
    """
    if not isinstance(payload, dict):
        raise InputError("Forecast request must be a JSON object.")
    allowed_top = {"zones", "weather_days"}
    unknown = set(payload) - allowed_top
    missing = allowed_top - set(payload)
    if unknown:
        raise InputError(f"Unknown forecast field(s): {', '.join(sorted(unknown))}.")
    if missing:
        raise InputError(f"Missing forecast field(s): {', '.join(sorted(missing))}.")

    zones_payload = payload["zones"]
    if not isinstance(zones_payload, list) or not 1 <= len(zones_payload) <= MAX_ZONES:
        raise InputError(f"zones must contain between 1 and {MAX_ZONES} zone records.")
    weather_payload = payload["weather_days"]
    if not isinstance(weather_payload, list) or len(weather_payload) != FORECAST_DAYS:
        raise InputError("weather_days must contain exactly seven daily records.")

    weather_days: list[dict[str, Any]] = []
    for position, item in enumerate(weather_payload, start=1):
        if not isinstance(item, dict):
            raise InputError(f"Weather day {position} must be a JSON object.")
        extra = set(item) - WEATHER_FIELDS
        missing_weather = WEATHER_FIELDS - set(item)
        if extra:
            raise InputError(f"Weather day {position} has unknown field(s): {', '.join(sorted(extra))}.")
        if missing_weather:
            raise InputError(f"Weather day {position} is missing: {', '.join(sorted(missing_weather))}.")
        index = _integer(item["day_index"], f"weather day {position} day_index", 1, FORECAST_DAYS)
        if index != position:
            raise InputError("weather_days must be ordered from day_index 1 through 7.")
        weather_days.append({
            "day_index": index,
            "eto_mm_day": _number(item["eto_mm_day"], f"day {index} eto_mm_day", 0.0, 30.0),
            "effective_rain_mm": _number(item["effective_rain_mm"], f"day {index} effective_rain_mm", 0.0, 500.0),
        })

    prepared: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    zone_fields = ZONE_REQUIRED | ZONE_OPTIONAL
    for position, item in enumerate(zones_payload, start=1):
        if not isinstance(item, dict):
            raise InputError(f"Zone {position} must be a JSON object.")
        extra = set(item) - zone_fields
        missing_zone = ZONE_REQUIRED - set(item)
        if extra:
            raise InputError(f"Zone {position} has unknown field(s): {', '.join(sorted(extra))}.")
        if missing_zone:
            raise InputError(f"Zone {position} is missing: {', '.join(sorted(missing_zone))}.")
        zone_id = item["zone_id"]
        zone_name = item["zone_name"]
        if not isinstance(zone_id, str) or not zone_id or len(zone_id) > 40 or not zone_id[0].isalnum() or any(not (char.isalnum() or char in "_-") for char in zone_id):
            raise InputError(f"Zone {position} zone_id must contain 1-40 letters, digits, underscores or hyphens.")
        if zone_id in seen_ids:
            raise InputError(f"Duplicate zone_id: {zone_id}.")
        seen_ids.add(zone_id)
        if not isinstance(zone_name, str) or not zone_name.strip() or len(zone_name.strip()) > 60:
            raise InputError(f"Zone {zone_id} zone_name must contain 1-60 characters.")
        crop_name = item.get("crop_name", "Unspecified")
        if not isinstance(crop_name, str) or len(crop_name) > 50:
            raise InputError(f"Zone {zone_id} crop_name must be a string of at most 50 characters.")
        priority = _integer(item.get("priority", 3), f"Zone {zone_id} priority", 1, 5)
        crop_stage = _stage(item.get("crop_stage", "unknown"), f"Zone {zone_id} crop_stage")

        stage_change_day = item.get("stage_change_day")
        has_stage_change = stage_change_day is not None
        if has_stage_change:
            stage_change_day = _integer(stage_change_day, f"Zone {zone_id} stage_change_day", 1, FORECAST_DAYS)
            if "next_crop_stage" not in item or "next_crop_coefficient" not in item:
                raise InputError(f"Zone {zone_id} must provide next_crop_stage and next_crop_coefficient with a stage change.")
            next_crop_stage = _stage(item["next_crop_stage"], f"Zone {zone_id} next_crop_stage")
            next_crop_coefficient = _number(item["next_crop_coefficient"], f"Zone {zone_id} next_crop_coefficient", 0.1, 2.5)
        else:
            if "next_crop_stage" in item or "next_crop_coefficient" in item:
                raise InputError(f"Zone {zone_id} next-stage values require stage_change_day.")
            next_crop_stage = None
            next_crop_coefficient = None

        prepared.append({
            "zone_id": zone_id,
            "zone_name": zone_name.strip(),
            "crop_name": crop_name,
            "priority": priority,
            "area_ha": _number(item["area_ha"], f"Zone {zone_id} area_ha", 0.01, 100000.0),
            "crop_coefficient": _number(item["crop_coefficient"], f"Zone {zone_id} crop_coefficient", 0.1, 2.5),
            "root_depth_m": _number(item["root_depth_m"], f"Zone {zone_id} root_depth_m", 0.05, 3.0),
            "available_water_mm_m": _number(item["available_water_mm_m"], f"Zone {zone_id} available_water_mm_m", 20.0, 300.0),
            "allowable_depletion_pct": _number(item["allowable_depletion_pct"], f"Zone {zone_id} allowable_depletion_pct", 10.0, 80.0),
            "current_depletion_pct": _number(item["current_depletion_pct"], f"Zone {zone_id} current_depletion_pct", 0.0, 100.0),
            "efficiency_pct": _number(item["efficiency_pct"], f"Zone {zone_id} efficiency_pct", 30.0, 100.0),
            "crop_stage": crop_stage,
            "stage_change_day": stage_change_day,
            "next_crop_stage": next_crop_stage,
            "next_crop_coefficient": next_crop_coefficient,
        })

    results: list[dict[str, Any]] = []
    for zone in prepared:
        taw = zone["available_water_mm_m"] * zone["root_depth_m"]
        raw = taw * zone["allowable_depletion_pct"] / 100.0
        depletion = taw * zone["current_depletion_pct"] / 100.0
        starting_depletion = depletion
        trigger_day: int | None = 0 if depletion >= raw - 1e-9 else None
        trigger_depletion = depletion if trigger_day == 0 else None
        daily: list[dict[str, Any]] = []

        for weather in weather_days:
            day_index = weather["day_index"]
            stage_changed = zone["stage_change_day"] is not None and day_index >= zone["stage_change_day"]
            stage_used = zone["next_crop_stage"] if stage_changed else zone["crop_stage"]
            kc_used = zone["next_crop_coefficient"] if stage_changed else zone["crop_coefficient"]
            crop_et = weather["eto_mm_day"] * kc_used
            before = depletion
            depletion = min(taw, max(0.0, before + crop_et - weather["effective_rain_mm"]))
            crossed = before < raw - 1e-9 and depletion >= raw - 1e-9
            if trigger_day is None and crossed:
                trigger_day = day_index
                trigger_depletion = depletion
            status = "trigger_reached" if depletion >= raw - 1e-9 else (
                "approaching" if depletion >= raw * 0.8 else "below_trigger"
            )
            daily.append({
                "day_index": day_index,
                "day_label": f"Day {day_index}",
                "crop_stage": stage_used,
                "crop_coefficient_used": round(kc_used, 3),
                "eto_mm_day": round(weather["eto_mm_day"], 2),
                "crop_et_mm_day": round(crop_et, 2),
                "effective_rain_mm": round(weather["effective_rain_mm"], 2),
                "starting_depletion_mm": round(before, 2),
                "projected_depletion_mm": round(depletion, 2),
                "projected_depletion_pct": round(depletion / taw * 100.0, 1),
                "trigger_threshold_mm": round(raw, 2),
                "trigger_margin_mm": round(raw - depletion, 2),
                "status": status,
            })

        final = daily[-1]
        if trigger_day == 0:
            risk_status = "triggered_now"
        elif trigger_day is not None:
            risk_status = "trigger_expected"
        elif final["projected_depletion_mm"] >= raw * 0.8:
            risk_status = "approaching"
        else:
            risk_status = "below_trigger"
        refill_depth = max(0.0, trigger_depletion or 0.0)
        gross_depth = refill_depth / (zone["efficiency_pct"] / 100.0)
        gross_volume = gross_depth * zone["area_ha"] * 10.0
        results.append({
            "zone_id": zone["zone_id"],
            "zone_name": zone["zone_name"],
            "crop_name": zone["crop_name"],
            "priority": zone["priority"],
            "crop_stage": zone["crop_stage"],
            "stage_change_day": zone["stage_change_day"],
            "next_crop_stage": zone["next_crop_stage"],
            "next_crop_coefficient": zone["next_crop_coefficient"],
            "total_available_water_mm": round(taw, 2),
            "trigger_threshold_mm": round(raw, 2),
            "starting_depletion_mm": round(starting_depletion, 2),
            "starting_depletion_pct": round(zone["current_depletion_pct"], 1),
            "final_projected_depletion_mm": final["projected_depletion_mm"],
            "final_projected_depletion_pct": final["projected_depletion_pct"],
            "trigger_day_index": trigger_day,
            "trigger_day_label": "Now" if trigger_day == 0 else (f"Day {trigger_day}" if trigger_day is not None else None),
            "risk_status": risk_status,
            "recommended_net_refill_mm": round(refill_depth, 2),
            "recommended_gross_depth_mm": round(gross_depth, 2),
            "recommended_gross_volume_m3": round(gross_volume, 2),
            "daily": daily,
        })

    results.sort(key=lambda item: (
        0 if item["risk_status"] == "triggered_now" else
        1 if item["risk_status"] == "trigger_expected" else
        2 if item["risk_status"] == "approaching" else 3,
        item["trigger_day_index"] if item["trigger_day_index"] is not None else FORECAST_DAYS + 1,
        -item["priority"],
        -item["final_projected_depletion_pct"],
        item["zone_id"],
    ))

    daily_outlook: list[dict[str, Any]] = []
    for day_index in range(1, FORECAST_DAYS + 1):
        day_rows = [zone["daily"][day_index - 1] for zone in results]
        new_zones = [zone for zone in results if zone["trigger_day_index"] == day_index]
        at_or_above = sum(1 for row in day_rows if row["status"] == "trigger_reached")
        daily_outlook.append({
            "day_index": day_index,
            "day_label": f"Day {day_index}",
            "zones_at_or_above_trigger": at_or_above,
            "newly_triggered_zones": len(new_zones),
            "new_trigger_volume_m3": round(fsum(zone["recommended_gross_volume_m3"] for zone in new_zones), 2),
            "average_projected_depletion_pct": round(fsum(row["projected_depletion_pct"] for row in day_rows) / len(day_rows), 1),
        })

    immediate_count = sum(1 for zone in results if zone["risk_status"] == "triggered_now")
    expected_count = sum(1 for zone in results if zone["risk_status"] == "trigger_expected")
    approaching_count = sum(1 for zone in results if zone["risk_status"] == "approaching")
    no_trigger_count = len(results) - immediate_count - expected_count - approaching_count
    if immediate_count:
        forecast_status = "immediate_attention"
        message = f"{immediate_count} zone(s) are already at or above their configured trigger."
    elif expected_count:
        forecast_status = "trigger_expected"
        message = f"{expected_count} zone(s) are projected to reach the configured trigger within seven days."
    elif approaching_count:
        forecast_status = "approaching"
        message = f"No zone crosses the trigger, but {approaching_count} zone(s) approach it by the end of the horizon."
    else:
        forecast_status = "no_trigger_expected"
        message = "No zone is projected to reach or closely approach its configured trigger within seven days."

    return {
        "forecast_status": forecast_status,
        "message": message,
        "forecast_horizon_days": FORECAST_DAYS,
        "zone_count": len(results),
        "immediate_zone_count": immediate_count,
        "trigger_within_horizon_zone_count": expected_count,
        "approaching_zone_count": approaching_count,
        "no_trigger_zone_count": no_trigger_count,
        "recommended_gross_volume_m3": round(fsum(zone["recommended_gross_volume_m3"] for zone in results), 2),
        "weather_days": weather_days,
        "daily_outlook": daily_outlook,
        "zones": results,
        "assumptions": [
            "The seven-day trajectory assumes no irrigation is applied during the forecast horizon.",
            "ET0 and effective rainfall for each day are operator-supplied scenario inputs, not live weather-provider data.",
            "ETc is calculated as daily ET0 multiplied by the operator-supplied crop coefficient for the active crop stage.",
            "An optional crop-stage transition applies the next stage and its supplied crop coefficient from the selected day onward; no universal crop coefficients are inferred.",
            "Effective rainfall is deducted directly from root-zone depletion; runoff, deep percolation, capillary rise and within-field variability are not simulated.",
            "The refill estimate is calculated at the first trigger (or from the current state when already triggered) and assumes refill to field capacity at the stated application efficiency.",
            "This is a decision-support projection, not a sensor reading, weather forecast, irrigation schedule or controller command.",
        ],
    }
