"""Validated root-zone water-balance model used by PRIME."""
from __future__ import annotations
from dataclasses import asdict, dataclass
from math import isfinite
from typing import Any


class InputError(ValueError):
    """Raised when an irrigation scenario contains invalid input."""


@dataclass(frozen=True, slots=True)
class IrrigationInput:
    area_ha: float
    eto_mm_day: float
    crop_coefficient: float
    root_depth_m: float
    available_water_mm_m: float
    allowable_depletion_pct: float
    current_depletion_pct: float
    efficiency_pct: float
    effective_rain_mm: float

    @classmethod
    def from_payload(cls, payload: Any) -> "IrrigationInput":
        if not isinstance(payload, dict):
            raise InputError("Request body must be a JSON object.")
        names = {
            "area_ha", "eto_mm_day", "crop_coefficient", "root_depth_m",
            "available_water_mm_m", "allowable_depletion_pct",
            "current_depletion_pct", "efficiency_pct", "effective_rain_mm",
        }
        unknown = set(payload) - names - {"crop_name"}
        if unknown:
            raise InputError(f"Unknown input field(s): {', '.join(sorted(unknown))}.")
        values: dict[str, float] = {}
        missing = []
        for name in names:
            if name not in payload:
                missing.append(name)
                continue
            raw = payload[name]
            if isinstance(raw, bool):
                raise InputError(f"{name} must be a number.")
            try:
                value = float(raw)
            except (TypeError, ValueError):
                raise InputError(f"{name} must be a number.") from None
            if not isfinite(value):
                raise InputError(f"{name} must be a finite number.")
            values[name] = value
        if missing:
            raise InputError(f"Missing required field(s): {', '.join(sorted(missing))}.")
        limits = {
            "area_ha": (0.01, 100000.0), "eto_mm_day": (0.0, 30.0),
            "crop_coefficient": (0.1, 2.5), "root_depth_m": (0.05, 3.0),
            "available_water_mm_m": (20.0, 300.0),
            "allowable_depletion_pct": (10.0, 80.0),
            "current_depletion_pct": (0.0, 100.0),
            "efficiency_pct": (30.0, 100.0), "effective_rain_mm": (0.0, 500.0),
        }
        for name, (lower, upper) in limits.items():
            if not lower <= values[name] <= upper:
                raise InputError(f"{name} must be between {lower:g} and {upper:g}.")
        return cls(**values)


@dataclass(frozen=True, slots=True)
class IrrigationResult:
    status: str
    status_label: str
    crop_et_mm_day: float
    total_available_water_mm: float
    readily_available_water_mm: float
    projected_depletion_mm: float
    projected_depletion_pct: float
    net_irrigation_mm: float
    gross_irrigation_mm: float
    gross_volume_m3: float
    days_to_trigger: float | None
    message: str
    assumptions: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def calculate_recommendation(inputs: IrrigationInput) -> IrrigationResult:
    """Estimate the 24-hour root-zone balance and irrigation requirement."""
    total_available = inputs.available_water_mm_m * inputs.root_depth_m
    readily_available = total_available * inputs.allowable_depletion_pct / 100.0
    crop_et = inputs.eto_mm_day * inputs.crop_coefficient
    starting_depletion = total_available * inputs.current_depletion_pct / 100.0
    projected_depletion = min(
        total_available,
        max(0.0, starting_depletion + crop_et - inputs.effective_rain_mm),
    )
    projected_pct = (projected_depletion / total_available) * 100.0
    trigger_reached = projected_depletion >= readily_available - 1e-9
    if trigger_reached:
        net_depth = projected_depletion
        gross_depth = net_depth / (inputs.efficiency_pct / 100.0)
        gross_volume = gross_depth * inputs.area_ha * 10.0
        days_to_trigger = 0.0
        status = "irrigate_now"
        status_label = "Irrigation advised"
        message = (
            "Projected root-zone depletion reaches the selected management threshold. "
            "Refill the estimated deficit, accounting for application efficiency."
        )
    else:
        net_depth = gross_depth = gross_volume = 0.0
        remaining = max(0.0, readily_available - projected_depletion)
        days_to_trigger = remaining / crop_et if crop_et > 0.0 else None
        status = "monitor"
        status_label = "Continue monitoring"
        message = (
            "The projected depletion remains below the selected management threshold. "
            "Recheck soil moisture and update rainfall and weather inputs."
        )
    return IrrigationResult(
        status=status, status_label=status_label,
        crop_et_mm_day=round(crop_et, 2),
        total_available_water_mm=round(total_available, 2),
        readily_available_water_mm=round(readily_available, 2),
        projected_depletion_mm=round(projected_depletion, 2),
        projected_depletion_pct=round(projected_pct, 1),
        net_irrigation_mm=round(net_depth, 2),
        gross_irrigation_mm=round(gross_depth, 2),
        gross_volume_m3=round(gross_volume, 1),
        days_to_trigger=round(days_to_trigger, 1) if days_to_trigger is not None else None,
        message=message,
        assumptions=(
            "A single, well-mixed root zone is assumed.",
            "Effective rainfall is treated as available to the root zone over the next 24 hours.",
            "Future rainfall and changes in crop coefficient are not forecast.",
            "Gross application assumes the stated field application efficiency.",
            "Confirm soil moisture, infiltration capacity and local irrigation constraints in the field.",
        ),
    )
