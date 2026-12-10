# SPDX-FileCopyrightText: 2026 Markus Trinler
# SPDX-License-Identifier: GPL-3.0-or-later
# Protocol constants from Markus Trinler's own TireMoni extension for
# OpenMQTTGateway 1.8.1, not from upstream. See NOTICE.md for provenance.

"""Constants for the TireMoni BLE integration."""

DOMAIN = "tiremoni_ble"
INTEGRATION_VERSION = "0.7.0"

BRAND_NAME = "TireMoni"
MANUFACTURER = "TireMoni / TireDog / TyreDog"

DEFAULT_POLL_INTERVAL_SECONDS = 30
DEFAULT_NOTIFICATION_HOLD_SECONDS = 15
DEFAULT_PRESSURE_SCALE = 0.9047
DEFAULT_PRESSURE_OFFSET_PSI = 0.0
DEFAULT_MAX_DATA_AGE_MINUTES = 60

CONF_MAX_DATA_AGE_MINUTES = "max_data_age_minutes"
CONF_FRONT_AXLE_SENSORS = "front_axle_sensors"
CONF_REAR_AXLE_SENSORS = "rear_axle_sensors"
CONF_FRONT_MIN_PRESSURE = "front_min_pressure"
CONF_FRONT_MAX_PRESSURE = "front_max_pressure"
CONF_REAR_MIN_PRESSURE = "rear_min_pressure"
CONF_REAR_MAX_PRESSURE = "rear_max_pressure"
CONF_MAX_TEMPERATURE = "max_temperature"

DEFAULT_FRONT_AXLE_SENSORS = ("1", "2")
DEFAULT_REAR_AXLE_SENSORS = ("3", "4")

WARNING_LIMIT_ENTITIES = {
    CONF_FRONT_MIN_PRESSURE: "input_number.min_reifendruck_vorderachse",
    CONF_FRONT_MAX_PRESSURE: "input_number.max_reifendruck_vorderachse",
    CONF_REAR_MIN_PRESSURE: "input_number.min_reifendruck_hinterachse",
    CONF_REAR_MAX_PRESSURE: "input_number.max_reifendruck_hinterachse",
    CONF_MAX_TEMPERATURE: "input_number.max_reifentemperatur",
}

TIREMONI_NUS_SERVICE_UUID = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
TIREMONI_NUS_RX_UUID = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
TIREMONI_NUS_TX_UUID = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"
TIREMONI_START_COMMAND = b"$A0240138#"

GATEWAY_RSSI_KEY = "gateway_rssi"
PRESSURE_KEY = "pressure"
TEMPERATURE_KEY = "temperature"
BATTERY_PERCENT_KEY = "battery_percent"
STATUS_KEY = "status"
DATA_CURRENT_KEY = "data_current"
TYRE_WARNING_KEY = "tyre_warning"
