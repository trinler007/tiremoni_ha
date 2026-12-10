# SPDX-FileCopyrightText: 2026 Markus Trinler
# SPDX-License-Identifier: GPL-3.0-or-later

"""Evaluate tyre warning limits independently of Home Assistant."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
import math
from typing import Any

from .const import (
    CONF_FRONT_MAX_PRESSURE,
    CONF_FRONT_MIN_PRESSURE,
    CONF_MAX_TEMPERATURE,
    CONF_REAR_MAX_PRESSURE,
    CONF_REAR_MIN_PRESSURE,
)
from .freshness import stale_sensor_ids
from .parser import TyreReading


@dataclass(frozen=True, slots=True)
class TyreWarningResult:
    """A warning takes priority over an otherwise incomplete assessment."""

    is_on: bool | None
    violations: tuple[dict[str, Any], ...]
    issues: tuple[str, ...]


def finite_number(value: Any) -> float | None:
    """Read a number without treating missing or unavailable states as zero."""
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def evaluate_tyre_warning(
    readings: Iterable[TyreReading],
    front_sensors: Iterable[str],
    rear_sensors: Iterable[str],
    limits: Mapping[str, float | None],
    last_seen: Mapping[str, datetime],
    now: datetime,
    max_age_minutes: int,
) -> TyreWarningResult:
    """Check pressure per axle and temperature for every known tyre.

    Strict inequalities trigger a warning. A known violation remains a
    warning even when other data are missing or stale. Only a complete,
    fresh assessment can report that no warning is present.
    """
    front = set(front_sensors)
    rear = set(rear_sensors)
    expected = front | rear
    issues: list[str] = []
    violations: list[dict[str, Any]] = []

    if not expected:
        issues.append("no_sensors_configured")
    for sensor_id in sorted(front & rear):
        issues.append(f"duplicate_axle_assignment:{sensor_id}")

    pressure_limits: dict[str, tuple[float | None, float | None]] = {}
    for axle, sensor_ids, min_key, max_key in (
        ("front", front, CONF_FRONT_MIN_PRESSURE, CONF_FRONT_MAX_PRESSURE),
        ("rear", rear, CONF_REAR_MIN_PRESSURE, CONF_REAR_MAX_PRESSURE),
    ):
        minimum = finite_number(limits.get(min_key))
        maximum = finite_number(limits.get(max_key))
        if sensor_ids:
            for key, value in ((min_key, minimum), (max_key, maximum)):
                if value is None:
                    issues.append(f"invalid_limit:{key}")
            if minimum is not None and maximum is not None and minimum > maximum:
                issues.append(f"invalid_pressure_range:{axle}")
                minimum = maximum = None
        pressure_limits[axle] = minimum, maximum

    max_temperature = finite_number(limits.get(CONF_MAX_TEMPERATURE))
    if max_temperature is None:
        issues.append(f"invalid_limit:{CONF_MAX_TEMPERATURE}")

    by_sensor = {reading.sensor_id: reading for reading in readings}
    stale = set(stale_sensor_ids(by_sensor, last_seen, now, max_age_minutes))
    for sensor_id in sorted(expected | by_sensor.keys()):
        reading = by_sensor.get(sensor_id)
        if reading is None:
            issues.append(f"missing_sensor:{sensor_id}")
            continue
        if sensor_id in stale:
            issues.append(f"stale_sensor:{sensor_id}")

        axle = None
        if sensor_id in front and sensor_id not in rear:
            axle = "front"
        elif sensor_id in rear and sensor_id not in front:
            axle = "rear"
        elif sensor_id not in expected:
            issues.append(f"unassigned_sensor:{sensor_id}")

        pressure = finite_number(reading.pressure_bar)
        temperature = finite_number(reading.temperature_c)
        checks: list[tuple[str, float, float, str]] = []
        if axle is not None:
            minimum, maximum = pressure_limits[axle]
            if pressure is None:
                issues.append(f"missing_pressure:{sensor_id}")
            else:
                if minimum is not None and pressure < minimum:
                    checks.append(("pressure_low", pressure, minimum, "bar"))
                if maximum is not None and pressure > maximum:
                    checks.append(("pressure_high", pressure, maximum, "bar"))

        if temperature is None:
            issues.append(f"missing_temperature:{sensor_id}")
        elif max_temperature is not None and temperature > max_temperature:
            checks.append(("temperature_high", temperature, max_temperature, "C"))

        for reason, value, limit, unit in checks:
            violations.append(
                {
                    "sensor_id": sensor_id,
                    "axle": axle,
                    "reason": reason,
                    "value": value,
                    "limit": limit,
                    "unit": unit,
                }
            )

    return TyreWarningResult(
        is_on=True if violations else None if issues else False,
        violations=tuple(violations),
        issues=tuple(issues),
    )
