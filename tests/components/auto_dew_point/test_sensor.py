"""Test the Auto Dew Point sensor platform."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import PERCENTAGE, Platform, UnitOfTemperature
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.auto_dew_point.const import DOMAIN

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant.common import MockConfigEntry


def create_source_device(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    *,
    temperature_unit: str = UnitOfTemperature.CELSIUS,
) -> tuple[str, str, str]:
    """Create a device with temperature and humidity source entities."""
    device_registry = dr.async_get(hass)
    device = device_registry.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        identifiers={(DOMAIN, "test-device")},
        name="Test device",
    )

    entity_registry = er.async_get(hass)
    temperature = entity_registry.async_get_or_create(
        domain=Platform.SENSOR,
        platform="test",
        unique_id="test-temperature",
        config_entry=mock_config_entry,
        device_id=device.id,
        original_device_class=SensorDeviceClass.TEMPERATURE,
        unit_of_measurement=temperature_unit,
    )
    humidity = entity_registry.async_get_or_create(
        domain=Platform.SENSOR,
        platform="test",
        unique_id="test-humidity",
        config_entry=mock_config_entry,
        device_id=device.id,
        original_device_class=SensorDeviceClass.HUMIDITY,
        unit_of_measurement=PERCENTAGE,
    )
    return device.id, temperature.entity_id, humidity.entity_id


def get_dew_point_entity(entity_registry: er.EntityRegistry) -> er.RegistryEntry:
    """Return the generated dew point registry entry."""
    entries = [
        entry
        for entry in entity_registry.entities.values()
        if entry.platform == DOMAIN
        if entry.unique_id.endswith("_dew_point")
    ]
    assert len(entries) == 1
    return entries[0]


async def test_celsius_dew_point_updates(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Test Celsius calculation and source state updates."""
    mock_config_entry.add_to_hass(hass)
    _, temperature_entity, humidity_entity = create_source_device(
        hass, mock_config_entry
    )
    hass.states.async_set(
        temperature_entity,
        "20",
        {
            "device_class": SensorDeviceClass.TEMPERATURE,
            "unit_of_measurement": UnitOfTemperature.CELSIUS,
        },
    )
    hass.states.async_set(
        humidity_entity,
        "50",
        {
            "device_class": SensorDeviceClass.HUMIDITY,
            "unit_of_measurement": PERCENTAGE,
        },
    )

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    dew_point = get_dew_point_entity(entity_registry)
    state = hass.states.get(dew_point.entity_id)
    assert state is not None
    assert state.state == "9.26"
    assert state.attributes["device_class"] == SensorDeviceClass.TEMPERATURE
    assert state.attributes["state_class"] == "measurement"
    assert state.attributes["temperature_entity"] == temperature_entity
    assert state.attributes["humidity_entity"] == humidity_entity

    hass.states.async_set(temperature_entity, "21")
    await hass.async_block_till_done()
    state = hass.states.get(dew_point.entity_id)
    assert state is not None
    assert state.state == "10.18"


async def test_fahrenheit_dew_point(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Test conversion of Fahrenheit source temperatures."""
    mock_config_entry.add_to_hass(hass)
    _, temperature_entity, humidity_entity = create_source_device(
        hass, mock_config_entry, temperature_unit=UnitOfTemperature.FAHRENHEIT
    )
    hass.states.async_set(
        temperature_entity,
        "68",
        {
            "device_class": SensorDeviceClass.TEMPERATURE,
            "unit_of_measurement": UnitOfTemperature.FAHRENHEIT,
        },
    )
    hass.states.async_set(
        humidity_entity,
        "50",
        {
            "device_class": SensorDeviceClass.HUMIDITY,
            "unit_of_measurement": PERCENTAGE,
        },
    )

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    dew_point = get_dew_point_entity(entity_registry)
    state = hass.states.get(dew_point.entity_id)
    assert state is not None
    assert state.state == "9.26"


@pytest.mark.parametrize(
    ("temperature", "humidity"),
    [
        pytest.param("unknown", "50", id="unknown_temperature"),
        pytest.param("20", "unknown", id="unknown_humidity"),
        pytest.param("20", "0", id="zero_humidity"),
        pytest.param("20", "101", id="humidity_above_100"),
    ],
)
async def test_invalid_source_values(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    temperature: str,
    humidity: str,
) -> None:
    """Test that invalid source values produce no dew point state."""
    mock_config_entry.add_to_hass(hass)
    _, temperature_entity, humidity_entity = create_source_device(
        hass, mock_config_entry
    )
    hass.states.async_set(
        temperature_entity,
        temperature,
        {
            "device_class": SensorDeviceClass.TEMPERATURE,
            "unit_of_measurement": UnitOfTemperature.CELSIUS,
        },
    )
    hass.states.async_set(
        humidity_entity,
        humidity,
        {
            "device_class": SensorDeviceClass.HUMIDITY,
            "unit_of_measurement": PERCENTAGE,
        },
    )

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    dew_point = get_dew_point_entity(entity_registry)
    state = hass.states.get(dew_point.entity_id)
    assert state is not None
    assert state.state == "unknown"


async def test_ambiguous_temperature_does_not_create_sensor(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Test that a device with multiple temperatures is skipped."""
    mock_config_entry.add_to_hass(hass)
    device_id, _, humidity_entity = create_source_device(hass, mock_config_entry)
    entity_registry.async_get_or_create(
        domain=Platform.SENSOR,
        platform="test",
        unique_id="second-temperature",
        config_entry=mock_config_entry,
        device_id=device_id,
        original_device_class=SensorDeviceClass.TEMPERATURE,
        unit_of_measurement=UnitOfTemperature.CELSIUS,
    )
    hass.states.async_set(
        humidity_entity,
        "50",
        {
            "device_class": SensorDeviceClass.HUMIDITY,
            "unit_of_measurement": PERCENTAGE,
        },
    )

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    dew_points = [
        entry
        for entry in entity_registry.entities.values()
        if entry.platform == DOMAIN
        if entry.unique_id.endswith("_dew_point")
    ]
    assert not dew_points
