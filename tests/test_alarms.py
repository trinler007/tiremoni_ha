# SPDX-FileCopyrightText: 2026 Markus Trinler
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.tiremoni_ble.alarms import (  # noqa: E402
    evaluate_tyre_warning,
    finite_number,
)
from custom_components.tiremoni_ble.const import (  # noqa: E402
    CONF_FRONT_MAX_PRESSURE,
    CONF_FRONT_MIN_PRESSURE,
    CONF_MAX_TEMPERATURE,
    CONF_REAR_MAX_PRESSURE,
    CONF_REAR_MIN_PRESSURE,
    DEFAULT_FRONT_AXLE_SENSORS,
    DEFAULT_REAR_AXLE_SENSORS,
)
from custom_components.tiremoni_ble.parser import TyreReading  # noqa: E402


class TyreWarningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
        self.front = DEFAULT_FRONT_AXLE_SENSORS
        self.rear = DEFAULT_REAR_AXLE_SENSORS
        self.readings = {
            sensor_id: TyreReading(
                sensor_id=sensor_id,
                pressure_bar=8 if sensor_id in self.front else 6,
                temperature_c=25,
            )
            for sensor_id in (*self.front, *self.rear)
        }
        self.last_seen = {sensor_id: self.now for sensor_id in self.readings}
        self.limits = {
            CONF_FRONT_MIN_PRESSURE: 7,
            CONF_FRONT_MAX_PRESSURE: 9,
            CONF_REAR_MIN_PRESSURE: 5,
            CONF_REAR_MAX_PRESSURE: 7,
            CONF_MAX_TEMPERATURE: 80,
        }

    def evaluate(self):
        return evaluate_tyre_warning(
            self.readings.values(),
            self.front,
            self.rear,
            self.limits,
            self.last_seen,
            self.now,
            60,
        )

    def change_reading(self, sensor_id, **changes) -> None:
        self.readings[sensor_id] = replace(self.readings[sensor_id], **changes)

    def test_all_clear_when_all_values_are_current_and_in_range(self) -> None:
        result = self.evaluate()
        self.assertIs(result.is_on, False)
        self.assertEqual(result.violations, ())
        self.assertEqual(result.issues, ())

    def test_pressure_limits_are_specific_to_the_axle(self) -> None:
        for sensor_id, pressure, reason in (
            ("1", 6.9, "pressure_low"),
            ("2", 9.1, "pressure_high"),
            ("3", 4.9, "pressure_low"),
            ("4", 7.1, "pressure_high"),
        ):
            with self.subTest(sensor_id=sensor_id, reason=reason):
                original = self.readings[sensor_id]
                self.change_reading(sensor_id, pressure_bar=pressure)
                result = self.evaluate()
                self.assertIs(result.is_on, True)
                self.assertEqual(len(result.violations), 1)
                self.assertEqual(result.violations[0]["sensor_id"], sensor_id)
                self.assertEqual(result.violations[0]["reason"], reason)
                self.assertEqual(
                    result.violations[0]["axle"],
                    "front" if sensor_id in self.front else "rear",
                )
                self.readings[sensor_id] = original

    def test_temperature_limit_applies_to_every_tyre(self) -> None:
        for sensor_id in self.readings:
            with self.subTest(sensor_id=sensor_id):
                self.change_reading(sensor_id, temperature_c=81)
                result = self.evaluate()
                self.assertIs(result.is_on, True)
                self.assertEqual(result.violations[0]["reason"], "temperature_high")
                self.change_reading(sensor_id, temperature_c=25)

    def test_values_at_the_exact_limits_are_not_warnings(self) -> None:
        for sensor_id, pressure in (("1", 7), ("2", 9), ("3", 5), ("4", 7)):
            self.change_reading(sensor_id, pressure_bar=pressure, temperature_c=80)
        self.assertIs(self.evaluate().is_on, False)

    def test_zero_pressure_triggers_low_pressure_warning(self) -> None:
        self.change_reading("1", pressure_bar=0)
        self.assertIs(self.evaluate().is_on, True)

    def test_multiple_violations_identify_values_and_limits(self) -> None:
        self.change_reading("2", pressure_bar=10, temperature_c=81)
        self.change_reading("4", pressure_bar=4)
        result = self.evaluate()
        self.assertEqual(len(result.violations), 3)
        self.assertEqual(
            result.violations[0],
            {
                "sensor_id": "2", "axle": "front", "reason": "pressure_high",
                "value": 10.0, "limit": 9.0, "unit": "bar",
            },
        )

    def test_warning_clears_after_values_return_to_normal(self) -> None:
        self.change_reading("1", pressure_bar=10)
        self.assertIs(self.evaluate().is_on, True)
        self.change_reading("1", pressure_bar=8)
        self.assertIs(self.evaluate().is_on, False)

    def test_helper_changes_reassess_existing_readings(self) -> None:
        self.limits[CONF_REAR_MAX_PRESSURE] = 5.5
        self.assertIs(self.evaluate().is_on, True)
        self.limits[CONF_REAR_MAX_PRESSURE] = 7
        self.assertIs(self.evaluate().is_on, False)

    def test_missing_helper_never_becomes_a_zero_limit(self) -> None:
        for key in self.limits:
            with self.subTest(helper=key):
                original = self.limits[key]
                self.limits[key] = None
                result = self.evaluate()
                self.assertIsNone(result.is_on)
                self.assertIn(f"invalid_limit:{key}", result.issues)
                self.limits[key] = original

    def test_invalid_pressure_range_does_not_make_an_all_clear(self) -> None:
        self.limits[CONF_FRONT_MIN_PRESSURE] = 10
        result = self.evaluate()
        self.assertIsNone(result.is_on)
        self.assertIn("invalid_pressure_range:front", result.issues)

    def test_known_warning_takes_priority_over_missing_helper(self) -> None:
        self.limits[CONF_MAX_TEMPERATURE] = None
        self.change_reading("1", pressure_bar=10)
        self.assertIs(self.evaluate().is_on, True)

    def test_missing_expected_tyre_is_unknown(self) -> None:
        del self.readings["4"]
        result = self.evaluate()
        self.assertIsNone(result.is_on)
        self.assertIn("missing_sensor:4", result.issues)

    def test_known_warning_takes_priority_over_missing_tyre(self) -> None:
        del self.readings["4"]
        self.change_reading("1", temperature_c=90)
        self.assertIs(self.evaluate().is_on, True)

    def test_missing_pressure_or_temperature_is_unknown(self) -> None:
        for field in ("pressure_bar", "temperature_c"):
            with self.subTest(field=field):
                original = self.readings["1"]
                self.change_reading("1", **{field: None})
                self.assertIsNone(self.evaluate().is_on)
                self.readings["1"] = original

    def test_nonfinite_readings_are_unknown(self) -> None:
        self.change_reading("1", pressure_bar=float("nan"))
        self.assertIsNone(self.evaluate().is_on)

    def test_stale_normal_reading_does_not_make_an_all_clear(self) -> None:
        self.last_seen["1"] = self.now - timedelta(minutes=60)
        result = self.evaluate()
        self.assertIsNone(result.is_on)
        self.assertIn("stale_sensor:1", result.issues)

    def test_stale_warning_remains_on(self) -> None:
        self.last_seen["1"] = self.now - timedelta(minutes=90)
        self.change_reading("1", pressure_bar=4)
        self.assertIs(self.evaluate().is_on, True)

    def test_missing_timestamp_does_not_make_an_all_clear(self) -> None:
        del self.last_seen["1"]
        self.assertIsNone(self.evaluate().is_on)

    def test_unassigned_tyre_has_temperature_warning_but_no_all_clear(self) -> None:
        self.readings["5"] = TyreReading(
            sensor_id="5", pressure_bar=6, temperature_c=25
        )
        self.last_seen["5"] = self.now
        self.assertIsNone(self.evaluate().is_on)
        self.assertIn("unassigned_sensor:5", self.evaluate().issues)
        self.change_reading("5", temperature_c=90)
        self.assertIs(self.evaluate().is_on, True)

    def test_extra_rear_tyre_uses_the_rear_limits(self) -> None:
        self.rear = (*self.rear, "5")
        self.readings["5"] = TyreReading(
            sensor_id="5", pressure_bar=8, temperature_c=25
        )
        self.last_seen["5"] = self.now
        result = self.evaluate()
        self.assertIs(result.is_on, True)
        self.assertEqual(result.violations[0]["sensor_id"], "5")
        self.assertEqual(result.violations[0]["limit"], 7)

    def test_duplicate_axle_assignment_cannot_report_normal(self) -> None:
        self.rear = (*self.rear, "1")
        result = self.evaluate()
        self.assertIsNone(result.is_on)
        self.assertIn("duplicate_axle_assignment:1", result.issues)

    def test_unused_axle_does_not_require_pressure_helpers(self) -> None:
        self.rear = ()
        self.readings = {key: self.readings[key] for key in self.front}
        self.limits[CONF_REAR_MIN_PRESSURE] = None
        self.limits[CONF_REAR_MAX_PRESSURE] = None
        self.assertIs(self.evaluate().is_on, False)

    def test_no_readings_is_unknown(self) -> None:
        self.readings = {}
        self.assertIsNone(self.evaluate().is_on)

    def test_empty_configuration_is_unknown(self) -> None:
        self.front = self.rear = ()
        self.readings = {}
        self.assertIsNone(self.evaluate().is_on)


class NumericHelperTests(unittest.TestCase):
    def test_valid_numbers_include_zero(self) -> None:
        self.assertEqual(finite_number("0"), 0)
        self.assertEqual(finite_number("8.5"), 8.5)
        self.assertEqual(finite_number(80), 80)

    def test_invalid_helper_states_are_not_numbers(self) -> None:
        for value in (None, "unknown", "unavailable", "", "nan", "inf", True):
            with self.subTest(value=value):
                self.assertIsNone(finite_number(value))


if __name__ == "__main__":
    unittest.main()
