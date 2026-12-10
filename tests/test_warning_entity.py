# SPDX-FileCopyrightText: 2026 Markus Trinler
# SPDX-License-Identifier: GPL-3.0-or-later

"""Exercise the HA adapter with a small fake entity lifecycle and event bus."""

from __future__ import annotations

from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.tiremoni_ble.const import (  # noqa: E402
    CONF_FRONT_MAX_PRESSURE,
    CONF_MAX_DATA_AGE_MINUTES,
    CONF_MAX_TEMPERATURE,
    WARNING_LIMIT_ENTITIES,
)
from custom_components.tiremoni_ble.parser import TyreReading  # noqa: E402


class CoordinatorEntityStub:
    def __init__(self, coordinator) -> None:
        self.coordinator = coordinator
        self.hass = coordinator.hass
        self.remove_callbacks = []
        self.writes = 0

    def __class_getitem__(cls, _item):
        return cls

    async def async_added_to_hass(self) -> None:
        pass

    def async_on_remove(self, remove) -> None:
        self.remove_callbacks.append(remove)

    def async_write_ha_state(self) -> None:
        self.writes += 1
        self.last_written_state = self.is_on


def module_stub(**members) -> ModuleType:
    module = ModuleType("ha_test_stub")
    module.__dict__.update(members)
    return module


class WarningEntityTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.subscriptions = []

        def track_state_change(_hass, entity_ids, listener):
            subscription = (set(entity_ids), listener)
            self.subscriptions.append(subscription)
            return lambda: self.subscriptions.remove(subscription)

        # Isolate only imported HA interfaces; warning logic uses real readings.
        stubs = {
            "homeassistant": module_stub(),
            "homeassistant.components": module_stub(),
            "homeassistant.components.binary_sensor": module_stub(
                BinarySensorDeviceClass=SimpleNamespace(PROBLEM="problem"),
                BinarySensorEntity=type("BinarySensorEntity", (), {}),
                BinarySensorEntityDescription=SimpleNamespace,
            ),
            "homeassistant.config_entries": module_stub(ConfigEntry=SimpleNamespace),
            "homeassistant.core": module_stub(
                HomeAssistant=SimpleNamespace,
                Event=SimpleNamespace,
                callback=lambda function: function,
            ),
            "homeassistant.helpers": module_stub(),
            "homeassistant.helpers.device_registry": module_stub(
                CONNECTION_BLUETOOTH="bluetooth", DeviceInfo=dict,
            ),
            "homeassistant.helpers.entity_platform": module_stub(
                AddConfigEntryEntitiesCallback=object,
            ),
            "homeassistant.helpers.event": module_stub(
                async_track_state_change_event=track_state_change,
            ),
            "homeassistant.helpers.update_coordinator": module_stub(
                CoordinatorEntity=CoordinatorEntityStub,
            ),
            "custom_components.tiremoni_ble.coordinator": module_stub(
                TireMoniDataUpdateCoordinator=SimpleNamespace,
            ),
        }
        spec = importlib.util.spec_from_file_location(
            "custom_components.tiremoni_ble._warning_entity_test",
            ROOT / "custom_components/tiremoni_ble/binary_sensor.py",
        )
        self.platform = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, stubs):
            spec.loader.exec_module(self.platform)

        self.states = {
            entity_id: SimpleNamespace(state=value)
            for entity_id, value in zip(
                WARNING_LIMIT_ENTITIES.values(), ("7", "9", "5", "7", "80")
            )
        }
        self.hass = SimpleNamespace(states=SimpleNamespace(get=self.states.get))
        self.coordinator = SimpleNamespace(
            hass=self.hass,
            address="AA:BB:CC:DD:EE:FF",
            gateway_name="TYREDOG",
            data=SimpleNamespace(
                gateway_name="TYREDOG",
                readings=tuple(
                    TyreReading(
                        sensor_id=str(number),
                        pressure_bar=8 if number <= 2 else 6,
                        temperature_c=25,
                    )
                    for number in range(1, 5)
                ),
                reading_last_seen={
                    str(number): datetime.now(timezone.utc)
                    for number in range(1, 5)
                },
            ),
        )
        self.entry = SimpleNamespace(
            options={CONF_MAX_DATA_AGE_MINUTES: 60}, runtime_data=self.coordinator
        )
        self.sensor = self.platform.TireMoniTyreWarningBinarySensor(
            self.coordinator, self.entry
        )

    def change_helper(self, entity_id, value) -> None:
        self.states[entity_id] = SimpleNamespace(state=value)
        for entity_ids, listener in list(self.subscriptions):
            if entity_id in entity_ids:
                listener(SimpleNamespace(data={"entity_id": entity_id}))

    async def test_helper_change_updates_warning_without_coordinator_refresh(self):
        await self.sensor.async_added_to_hass()
        self.assertIs(self.sensor.is_on, False)
        entity_id = WARNING_LIMIT_ENTITIES[CONF_FRONT_MAX_PRESSURE]
        self.change_helper(entity_id, "7.5")
        self.assertEqual(self.sensor.writes, 1)
        self.assertIs(self.sensor.last_written_state, True)
        self.assertEqual(
            self.sensor.extra_state_attributes["warning_sensors"], ["1", "2"]
        )
        self.change_helper(entity_id, "9")
        self.assertEqual(self.sensor.writes, 2)
        self.assertIs(self.sensor.last_written_state, False)

    async def test_missing_and_restored_helper_recalculate_state(self):
        await self.sensor.async_added_to_hass()
        entity_id = WARNING_LIMIT_ENTITIES[CONF_MAX_TEMPERATURE]
        self.change_helper(entity_id, "unavailable")
        self.assertIsNone(self.sensor.last_written_state)
        self.change_helper(entity_id, "80")
        self.assertIs(self.sensor.last_written_state, False)

    async def test_event_subscriptions_are_removed_on_unload(self):
        await self.sensor.async_added_to_hass()
        self.assertEqual(len(self.subscriptions), 1)
        for remove in self.sensor.remove_callbacks:
            remove()
        self.assertEqual(self.subscriptions, [])
        self.change_helper(WARNING_LIMIT_ENTITIES[CONF_FRONT_MAX_PRESSURE], "7.5")
        self.assertEqual(self.sensor.writes, 0)

    async def test_custom_helper_is_tracked_instead_of_default(self):
        alternate_id = "input_number.custom_front_max"
        self.entry.options[CONF_FRONT_MAX_PRESSURE] = alternate_id
        self.states[alternate_id] = SimpleNamespace(state="9")
        sensor = self.platform.TireMoniTyreWarningBinarySensor(
            self.coordinator, self.entry
        )
        await sensor.async_added_to_hass()
        self.change_helper(WARNING_LIMIT_ENTITIES[CONF_FRONT_MAX_PRESSURE], "7.5")
        self.assertEqual(sensor.writes, 0)
        self.change_helper(alternate_id, "7.5")
        self.assertEqual(sensor.writes, 1)
        self.assertIs(sensor.last_written_state, True)

    async def test_setup_adds_both_gateway_binary_sensors(self):
        entities = []
        await self.platform.async_setup_entry(self.hass, self.entry, entities.extend)
        self.assertEqual(len(entities), 2)
        self.assertNotEqual(entities[0]._attr_unique_id, entities[1]._attr_unique_id)
        self.assertEqual(entities[1].entity_description.device_class, "problem")


if __name__ == "__main__":
    unittest.main()
