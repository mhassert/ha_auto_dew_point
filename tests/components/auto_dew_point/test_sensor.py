"""Test the Auto Dew Point sensor platform."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import (
    PERCENTAGE,
    STATE_UNAVAILABLE,
    Platform,
    UnitOfTemperature,
)
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_registry import RegistryEntryDisabler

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


def create_device(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    key: str,
) -> str:
    """Create a test device with a stable unique identifier."""
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        identifiers={(DOMAIN, key)},
        name=key.replace("-", " ").title(),
    )
    return device.id


def create_source_entity(  # noqa: PLR0913
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    *,
    unique_id: str,
    device_id: str | None,
    device_class: str | None,
    unit: str | None,
    value: str = "20",
    domain: str = Platform.SENSOR,
    disabled_by: RegistryEntryDisabler | None = None,
) -> str:
    """Register a source entity and create a matching state."""
    entity = er.async_get(hass).async_get_or_create(
        domain=domain,
        platform="test",
        unique_id=unique_id,
        config_entry=mock_config_entry,
        device_id=device_id,
        original_device_class=device_class,
        unit_of_measurement=unit,
        disabled_by=disabled_by,
    )
    attributes: dict[str, str] = {}
    if device_class is not None:
        attributes["device_class"] = device_class
    if unit is not None:
        attributes["unit_of_measurement"] = unit
    hass.states.async_set(entity.entity_id, value, attributes)
    return entity.entity_id


async def setup_integration(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Set up the integration after its test entities have been registered."""
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()


def get_dew_point_entities(
    entity_registry: er.EntityRegistry,
) -> list[er.RegistryEntry]:
    """Return all generated dew point entity registry entries."""
    return [
        entry
        for entry in entity_registry.entities.values()
        if entry.platform == DOMAIN and entry.unique_id.endswith("_dew_point")
    ]


def get_dew_point_entity(entity_registry: er.EntityRegistry) -> er.RegistryEntry:
    """Return the generated dew point registry entry."""
    entries = get_dew_point_entities(entity_registry)
    assert len(entries) == 1
    return entries[0]


async def test_celsius_dew_point_updates(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Test Celsius calculation and source state updates."""
    mock_config_entry.add_to_hass(hass)
    device_id, temperature_entity, humidity_entity = create_source_device(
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
    assert dew_point.unique_id == f"{device_id}_dew_point"
    assert dew_point.entity_id == "sensor.test_device_dewpoint"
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


async def test_registry_create_completes_source_pair(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Create a dew point sensor when a new source completes a pair."""
    mock_config_entry.add_to_hass(hass)
    device_id = create_device(hass, mock_config_entry, "create-pair")
    temperature_entity = create_source_entity(
        hass,
        mock_config_entry,
        unique_id="create-pair-temperature",
        device_id=device_id,
        device_class=SensorDeviceClass.TEMPERATURE,
        unit=UnitOfTemperature.CELSIUS,
        value="20",
    )
    await setup_integration(hass, mock_config_entry)

    humidity_entity = create_source_entity(
        hass,
        mock_config_entry,
        unique_id="create-pair-humidity",
        device_id=device_id,
        device_class=SensorDeviceClass.HUMIDITY,
        unit=PERCENTAGE,
        value="50",
    )
    await hass.async_block_till_done()

    dewpoint = get_dew_point_entity(entity_registry)
    state = hass.states.get(dewpoint.entity_id)
    assert state is not None
    assert state.state == "9.26"
    runtime_data = mock_config_entry.runtime_data
    assert len(runtime_data.active_sensors) == 1
    assert runtime_data.entity2device_or_sensor[temperature_entity][1] is not None
    assert runtime_data.entity2device_or_sensor[humidity_entity][1] is not None


async def test_registry_create_makes_pair_ambiguous(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Remove an active dew point sensor when a second source makes it ambiguous."""
    mock_config_entry.add_to_hass(hass)
    device_id, temperature_entity, humidity_entity = create_source_device(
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
    await setup_integration(hass, mock_config_entry)

    assert len(get_dew_point_entities(entity_registry)) == 1
    second_temperature = create_source_entity(
        hass,
        mock_config_entry,
        unique_id="create-ambiguous-second-temperature",
        device_id=device_id,
        device_class=SensorDeviceClass.TEMPERATURE,
        unit=UnitOfTemperature.CELSIUS,
        value="21",
    )
    await hass.async_block_till_done()

    assert not get_dew_point_entities(entity_registry)
    runtime_data = mock_config_entry.runtime_data
    assert not runtime_data.active_sensors
    assert runtime_data.entity2device_or_sensor[temperature_entity] == (device_id, None)
    assert runtime_data.entity2device_or_sensor[second_temperature] == (device_id, None)


@pytest.mark.parametrize(
    (
        "case",
        "domain",
        "device_class",
        "unit",
        "device_relation",
        "disabled_by",
    ),
    [
        pytest.param(
            "other_domain",
            Platform.BINARY_SENSOR,
            "motion",
            None,
            "same_device",
            None,
            id="other_domain",
        ),
        pytest.param(
            "wrong_class",
            Platform.SENSOR,
            SensorDeviceClass.PRESSURE,
            "hPa",
            "same_device",
            None,
            id="wrong_class",
        ),
        pytest.param(
            "unsupported_unit",
            Platform.SENSOR,
            SensorDeviceClass.TEMPERATURE,
            "K",
            "same_device",
            None,
            id="unsupported_unit",
        ),
        pytest.param(
            "no_device",
            Platform.SENSOR,
            SensorDeviceClass.TEMPERATURE,
            UnitOfTemperature.CELSIUS,
            "unattached",
            None,
            id="no_device",
        ),
        pytest.param(
            "disabled",
            Platform.SENSOR,
            SensorDeviceClass.TEMPERATURE,
            UnitOfTemperature.CELSIUS,
            "same_device",
            RegistryEntryDisabler.USER,
            id="disabled",
        ),
    ],
)
async def test_registry_create_ignores_unsuitable_entities(  # noqa: PLR0913, PLR0917
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    case: str,
    domain: str,
    device_class: str,
    unit: str | None,
    device_relation: str,
    disabled_by: RegistryEntryDisabler | None,
) -> None:
    """Ignore created entities that cannot be valid dew point sources."""
    mock_config_entry.add_to_hass(hass)
    device_id, temperature_entity, humidity_entity = create_source_device(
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
    await setup_integration(hass, mock_config_entry)
    original_dewpoint = get_dew_point_entity(entity_registry)
    original_sensor = mock_config_entry.runtime_data.active_sensors[
        original_dewpoint.unique_id
    ]

    source_device_id = device_id if device_relation == "same_device" else None
    entity_id = create_source_entity(
        hass,
        mock_config_entry,
        unique_id=f"irrelevant-{case}",
        device_id=source_device_id,
        device_class=device_class,
        unit=unit,
        domain=domain,
        disabled_by=disabled_by,
    )
    await hass.async_block_till_done()

    assert get_dew_point_entities(entity_registry) == [original_dewpoint]
    runtime_data = mock_config_entry.runtime_data
    assert list(runtime_data.active_sensors.values()) == [original_sensor]
    assert entity_id not in runtime_data.entity2device_or_sensor


async def test_registry_update_of_own_entity_is_ignored(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Ignore updates to our own generated entity without duplicating it."""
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
    await setup_integration(hass, mock_config_entry)
    dewpoint = get_dew_point_entity(entity_registry)
    runtime_data = mock_config_entry.runtime_data
    sensor = runtime_data.active_sensors[dewpoint.unique_id]

    entity_registry.async_update_entity(dewpoint.entity_id, name="Custom dew point")
    await hass.async_block_till_done()

    assert [entry.entity_id for entry in get_dew_point_entities(entity_registry)] == [
        dewpoint.entity_id
    ]
    assert runtime_data.active_sensors == {dewpoint.unique_id: sensor}


async def test_registry_update_renames_used_source(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Rebuild the derived sensor and listeners when a source is renamed."""
    mock_config_entry.add_to_hass(hass)
    device_id, temperature_entity, humidity_entity = create_source_device(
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
    await setup_integration(hass, mock_config_entry)
    old_dewpoint = get_dew_point_entity(entity_registry)
    assert old_dewpoint.unique_id == f"{device_id}_dew_point"
    assert old_dewpoint.entity_id == "sensor.test_device_dewpoint"

    new_temperature_entity = f"{temperature_entity}_renamed"

    entity_registry.async_update_entity(
        temperature_entity,
        new_entity_id=new_temperature_entity,
    )
    await hass.async_block_till_done()

    hass.states.async_set(
        new_temperature_entity,
        "20",
        {
            "device_class": SensorDeviceClass.TEMPERATURE,
            "unit_of_measurement": UnitOfTemperature.CELSIUS,
        },
    )
    await hass.async_block_till_done()

    new_dewpoint = get_dew_point_entity(entity_registry)
    assert new_dewpoint.unique_id == old_dewpoint.unique_id
    assert new_dewpoint.entity_id == old_dewpoint.entity_id
    state = hass.states.get(new_dewpoint.entity_id)
    assert state is not None
    assert state.attributes["temperature_entity"] == new_temperature_entity
    assert state.attributes["humidity_entity"] == humidity_entity

    hass.states.async_set(temperature_entity, "5")
    await hass.async_block_till_done()
    state = hass.states.get(new_dewpoint.entity_id)
    assert state is not None
    assert state.state == "9.26"
    hass.states.async_set(new_temperature_entity, "21")
    await hass.async_block_till_done()
    state = hass.states.get(new_dewpoint.entity_id)
    assert state is not None
    assert state.state == "10.18"


async def test_registry_update_disables_used_source(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Remove the derived sensor and source mappings when a source is disabled."""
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
    await setup_integration(hass, mock_config_entry)
    dewpoint = get_dew_point_entity(entity_registry)

    entity_registry.async_update_entity(
        temperature_entity,
        disabled_by=RegistryEntryDisabler.USER,
    )
    await hass.async_block_till_done()

    runtime_data = mock_config_entry.runtime_data
    assert not get_dew_point_entities(entity_registry)
    assert entity_registry.async_get(dewpoint.entity_id) is None
    assert (
        entity_registry.async_get_entity_id("sensor", DOMAIN, dewpoint.unique_id)
        is None
    )
    assert not runtime_data.active_sensors
    assert temperature_entity not in runtime_data.entity2device_or_sensor
    assert humidity_entity not in runtime_data.entity2device_or_sensor


@pytest.mark.parametrize(
    ("source_kind", "new_device_class", "new_unit", "new_value"),
    [
        pytest.param(
            "temperature",
            SensorDeviceClass.PRESSURE,
            "hPa",
            "1013",
            id="temperature-class-changed",
        ),
        pytest.param(
            "temperature",
            SensorDeviceClass.TEMPERATURE,
            "K",
            "293.15",
            id="temperature-unit-unsupported",
        ),
        pytest.param(
            "humidity",
            SensorDeviceClass.PRESSURE,
            "hPa",
            "1013",
            id="humidity-class-changed",
        ),
        pytest.param(
            "humidity",
            SensorDeviceClass.HUMIDITY,
            "ratio",
            "0.5",
            id="humidity-unit-unsupported",
        ),
    ],
)
async def test_registry_update_makes_used_source_invalid(  # noqa: PLR0913, PLR0917
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    source_kind: str,
    new_device_class: str,
    new_unit: str,
    new_value: str,
) -> None:
    """Remove the derived sensor when a used source becomes unsuitable."""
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
    await setup_integration(hass, mock_config_entry)
    source_entity = (
        temperature_entity if source_kind == "temperature" else humidity_entity
    )
    hass.states.async_set(
        source_entity,
        new_value,
        {
            "device_class": new_device_class,
            "unit_of_measurement": new_unit,
        },
    )

    entity_registry.async_update_entity(
        source_entity,
        original_device_class=new_device_class,
        unit_of_measurement=new_unit,
    )
    await hass.async_block_till_done()

    runtime_data = mock_config_entry.runtime_data
    assert not get_dew_point_entities(entity_registry)
    assert not runtime_data.active_sensors


async def test_registry_update_completes_source_pair(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Create a dew point sensor when an unsuitable source becomes suitable."""
    mock_config_entry.add_to_hass(hass)
    device_id = create_device(hass, mock_config_entry, "invalid-source-becomes-valid")
    temperature_entity = create_source_entity(
        hass,
        mock_config_entry,
        unique_id="invalid-temperature-becomes-valid",
        device_id=device_id,
        device_class=SensorDeviceClass.PRESSURE,
        unit="hPa",
        value="1013",
    )
    humidity_entity = create_source_entity(
        hass,
        mock_config_entry,
        unique_id="invalid-source-becomes-valid-humidity",
        device_id=device_id,
        device_class=SensorDeviceClass.HUMIDITY,
        unit=PERCENTAGE,
        value="50",
    )
    await setup_integration(hass, mock_config_entry)
    assert not get_dew_point_entities(entity_registry)
    assert not mock_config_entry.runtime_data.active_sensors

    hass.states.async_set(
        temperature_entity,
        "20",
        {
            "device_class": SensorDeviceClass.TEMPERATURE,
            "unit_of_measurement": UnitOfTemperature.CELSIUS,
        },
    )
    entity_registry.async_update_entity(
        temperature_entity,
        original_device_class=SensorDeviceClass.TEMPERATURE,
        unit_of_measurement=UnitOfTemperature.CELSIUS,
    )
    await hass.async_block_till_done()

    dewpoint = get_dew_point_entity(entity_registry)
    state = hass.states.get(dewpoint.entity_id)
    assert state is not None
    assert state.state == "9.26"
    assert state.attributes["temperature_entity"] == temperature_entity
    assert state.attributes["humidity_entity"] == humidity_entity
    assert len(mock_config_entry.runtime_data.active_sensors) == 1


async def test_registry_update_makes_invalid_source_valid_and_makes_pair_ambiguous(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Remove an active dew point sensor when a second source becomes suitable and makes it ambiguous."""  # noqa: E501
    mock_config_entry.add_to_hass(hass)
    device_id, temperature_entity, humidity_entity = create_source_device(
        hass, mock_config_entry
    )
    second_temperature_entity = create_source_entity(
        hass,
        mock_config_entry,
        unique_id="invalid-temperature-becomes-valid",
        device_id=device_id,
        device_class=SensorDeviceClass.PRESSURE,
        unit="hPa",
        value="1013",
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
    await setup_integration(hass, mock_config_entry)

    dewpoint = get_dew_point_entity(entity_registry)
    state = hass.states.get(dewpoint.entity_id)
    assert state is not None
    assert state.state == "9.26"
    assert state.attributes["temperature_entity"] == temperature_entity
    assert state.attributes["humidity_entity"] == humidity_entity
    assert len(mock_config_entry.runtime_data.active_sensors) == 1

    hass.states.async_set(
        second_temperature_entity,
        "33",
        {
            "device_class": SensorDeviceClass.TEMPERATURE,
            "unit_of_measurement": UnitOfTemperature.CELSIUS,
        },
    )
    entity_registry.async_update_entity(
        second_temperature_entity,
        original_device_class=SensorDeviceClass.TEMPERATURE,
        unit_of_measurement=UnitOfTemperature.CELSIUS,
    )
    await hass.async_block_till_done()
    assert not get_dew_point_entities(entity_registry)
    assert not mock_config_entry.runtime_data.active_sensors
    assert (
        mock_config_entry.runtime_data.entity2device_or_sensor[temperature_entity][0]
        == device_id
    )
    assert (
        mock_config_entry.runtime_data.entity2device_or_sensor[
            second_temperature_entity
        ][0]
        == device_id
    )


async def test_registry_update_keeps_sensor_for_celsius_to_fahrenheit(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Rebuild and correctly calculate after a supported unit change."""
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
    await setup_integration(hass, mock_config_entry)
    original_dewpoint = get_dew_point_entity(entity_registry)
    temperature_state = hass.states.get(temperature_entity)
    assert temperature_state is not None
    hass.states.async_set(
        temperature_entity,
        "68",
        {
            **temperature_state.attributes,
            "unit_of_measurement": UnitOfTemperature.FAHRENHEIT,
        },
    )
    entity_registry.async_update_entity(
        temperature_entity,
        unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
    )
    await hass.async_block_till_done()

    dewpoint = get_dew_point_entity(entity_registry)
    assert dewpoint.unique_id == original_dewpoint.unique_id
    assert dewpoint.entity_id == original_dewpoint.entity_id
    state = hass.states.get(dewpoint.entity_id)
    assert state is not None
    assert state.state == "9.26"
    assert len(mock_config_entry.runtime_data.active_sensors) == 1


async def test_registry_update_moves_source_between_devices(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Re-evaluate both devices when a source is reassigned."""
    mock_config_entry.add_to_hass(hass)
    device_a = create_device(hass, mock_config_entry, "move-device-a")
    device_b = create_device(hass, mock_config_entry, "move-device-b")
    temperature_a = create_source_entity(
        hass,
        mock_config_entry,
        unique_id="move-temperature-a",
        device_id=device_a,
        device_class=SensorDeviceClass.TEMPERATURE,
        unit=UnitOfTemperature.CELSIUS,
        value="20",
    )
    create_source_entity(
        hass,
        mock_config_entry,
        unique_id="move-humidity-a",
        device_id=device_a,
        device_class=SensorDeviceClass.HUMIDITY,
        unit=PERCENTAGE,
        value="50",
    )
    humidity_b = create_source_entity(
        hass,
        mock_config_entry,
        unique_id="move-humidity-b",
        device_id=device_b,
        device_class=SensorDeviceClass.HUMIDITY,
        unit=PERCENTAGE,
        value="50",
    )
    await setup_integration(hass, mock_config_entry)
    original_dewpoint = get_dew_point_entity(entity_registry)
    assert original_dewpoint.unique_id == f"{device_a}_dew_point"
    assert original_dewpoint.entity_id == "sensor.move_device_a_dewpoint"

    entity_registry.async_update_entity(temperature_a, device_id=device_b)
    await hass.async_block_till_done()

    dewpoints = get_dew_point_entities(entity_registry)
    assert len(dewpoints) == 1
    assert dewpoints[0].unique_id == f"{device_b}_dew_point"
    assert dewpoints[0].entity_id == "sensor.move_device_b_dewpoint"
    assert dewpoints[0].unique_id != original_dewpoint.unique_id
    assert dewpoints[0].entity_id != original_dewpoint.entity_id
    state = hass.states.get(dewpoints[0].entity_id)
    assert state is not None
    assert state.attributes["temperature_entity"] == temperature_a
    assert state.attributes["humidity_entity"] == humidity_b
    assert len(mock_config_entry.runtime_data.active_sensors) == 1
    active_sensor = next(iter(mock_config_entry.runtime_data.active_sensors.values()))
    assert active_sensor.target_device_id == device_b


async def test_registry_update_of_irrelevant_property_keeps_one_sensor(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Keep one consistent sensor after a harmless source registry update."""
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
    await setup_integration(hass, mock_config_entry)
    original_dewpoint = get_dew_point_entity(entity_registry)
    old_sensor = next(iter(mock_config_entry.runtime_data.active_sensors.values()))

    entity_registry.async_update_entity(temperature_entity, name="Updated label")
    await hass.async_block_till_done()

    assert len(get_dew_point_entities(entity_registry)) == 1
    dewpoint = get_dew_point_entity(entity_registry)
    assert dewpoint.unique_id == original_dewpoint.unique_id
    assert dewpoint.entity_id == original_dewpoint.entity_id
    assert len(mock_config_entry.runtime_data.active_sensors) == 1
    new_sensor = next(iter(mock_config_entry.runtime_data.active_sensors.values()))
    assert new_sensor.temperature_entity_id == temperature_entity
    assert new_sensor.humidity_entity_id == humidity_entity
    assert new_sensor is not old_sensor


async def test_registry_remove_used_source_removes_sensor_and_runtime_state(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Remove an active dew point sensor when one of its sources is deleted."""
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
    await setup_integration(hass, mock_config_entry)
    dewpoint = get_dew_point_entity(entity_registry)

    entity_registry.async_remove(temperature_entity)
    await hass.async_block_till_done()

    runtime_data = mock_config_entry.runtime_data
    assert entity_registry.async_get(dewpoint.entity_id) is None
    assert (
        entity_registry.async_get_entity_id("sensor", DOMAIN, dewpoint.unique_id)
        is None
    )
    assert not runtime_data.active_sensors
    assert temperature_entity not in runtime_data.entity2device_or_sensor
    assert humidity_entity not in runtime_data.entity2device_or_sensor


@pytest.mark.parametrize(
    ("temperature_count", "expected_dewpoints"),
    [(2, 1), (3, 0)],
    ids=["ambiguity-resolved", "ambiguity-remains"],
)
async def test_registry_remove_blocking_source_rescans_device(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    temperature_count: int,
    expected_dewpoints: int,
) -> None:
    """Re-scan a blocked device after a blocking source is removed."""
    mock_config_entry.add_to_hass(hass)
    device_id = create_device(hass, mock_config_entry, "remove-blocker")
    temperature_entities = [
        create_source_entity(
            hass,
            mock_config_entry,
            unique_id=f"remove-blocker-temperature-{index}",
            device_id=device_id,
            device_class=SensorDeviceClass.TEMPERATURE,
            unit=UnitOfTemperature.CELSIUS,
            value=str(20 + index),
        )
        for index in range(temperature_count)
    ]
    humidity_entity = create_source_entity(
        hass,
        mock_config_entry,
        unique_id="remove-blocker-humidity",
        device_id=device_id,
        device_class=SensorDeviceClass.HUMIDITY,
        unit=PERCENTAGE,
        value="50",
    )
    await setup_integration(hass, mock_config_entry)
    assert not get_dew_point_entities(entity_registry)

    entity_registry.async_remove(temperature_entities[0])
    await hass.async_block_till_done()

    dewpoints = get_dew_point_entities(entity_registry)
    assert len(dewpoints) == expected_dewpoints
    if expected_dewpoints:
        assert dewpoints[0].unique_id == f"{device_id}_dew_point"
        assert entity_registry.async_get(dewpoints[0].entity_id) == dewpoints[0]
        state = hass.states.get(dewpoints[0].entity_id)
        assert state is not None
        assert state.attributes["temperature_entity"] == temperature_entities[1]
        assert state.attributes["humidity_entity"] == humidity_entity
    else:
        assert not mock_config_entry.runtime_data.active_sensors


async def test_registry_remove_generated_entity_cleans_runtime_state(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Forget runtime references when the generated entity is manually deleted."""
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
    await setup_integration(hass, mock_config_entry)
    dewpoint = get_dew_point_entity(entity_registry)

    entity_registry.async_remove(dewpoint.entity_id)
    await hass.async_block_till_done()

    runtime_data = mock_config_entry.runtime_data
    assert not runtime_data.active_sensors
    assert temperature_entity not in runtime_data.entity2device_or_sensor
    assert humidity_entity not in runtime_data.entity2device_or_sensor
    assert entity_registry.async_get(dewpoint.entity_id) is None


async def test_registry_remove_untracked_entity_does_not_change_other_sensor(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Ignore removal of an entity unrelated to any generated sensor."""
    mock_config_entry.add_to_hass(hass)
    device_id, temperature_entity, humidity_entity = create_source_device(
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
    await setup_integration(hass, mock_config_entry)
    original_dewpoint = get_dew_point_entity(entity_registry)
    unrelated = entity_registry.async_get_or_create(
        domain=Platform.SENSOR,
        platform="test",
        unique_id="untracked-pressure",
        config_entry=mock_config_entry,
        device_id=device_id,
        original_device_class=SensorDeviceClass.PRESSURE,
        unit_of_measurement="hPa",
    )
    await hass.async_block_till_done()

    entity_registry.async_remove(unrelated.entity_id)
    await hass.async_block_till_done()

    assert get_dew_point_entities(entity_registry) == [original_dewpoint]
    remaining_dewpoint = get_dew_point_entity(entity_registry)
    assert remaining_dewpoint.unique_id == original_dewpoint.unique_id
    assert remaining_dewpoint.entity_id == original_dewpoint.entity_id
    assert len(mock_config_entry.runtime_data.active_sensors) == 1


async def test_registry_change_on_one_device_does_not_affect_another(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Keep the other device's dew point sensor when one device gets ambiguous."""
    mock_config_entry.add_to_hass(hass)
    device_a = create_device(hass, mock_config_entry, "isolation-a")
    device_b = create_device(hass, mock_config_entry, "isolation-b")
    for key, device_id in (("isolation-a", device_a), ("isolation-b", device_b)):
        create_source_entity(
            hass,
            mock_config_entry,
            unique_id=f"{key}-temperature",
            device_id=device_id,
            device_class=SensorDeviceClass.TEMPERATURE,
            unit=UnitOfTemperature.CELSIUS,
            value="20",
        )
        create_source_entity(
            hass,
            mock_config_entry,
            unique_id=f"{key}-humidity",
            device_id=device_id,
            device_class=SensorDeviceClass.HUMIDITY,
            unit=PERCENTAGE,
            value="50",
        )
    await setup_integration(hass, mock_config_entry)
    assert len(get_dew_point_entities(entity_registry)) == len((device_a, device_b))
    device_b_sensor = next(
        sensor
        for sensor in mock_config_entry.runtime_data.active_sensors.values()
        if sensor.target_device_id == device_b
    )
    device_b_dewpoint = entity_registry.async_get_entity_id(
        "sensor", DOMAIN, device_b_sensor.unique_id
    )

    create_source_entity(
        hass,
        mock_config_entry,
        unique_id="isolation-a-second-temperature",
        device_id=device_a,
        device_class=SensorDeviceClass.TEMPERATURE,
        unit=UnitOfTemperature.CELSIUS,
        value="21",
    )
    await hass.async_block_till_done()

    dewpoints = get_dew_point_entities(entity_registry)
    assert len(dewpoints) == 1
    assert dewpoints[0].unique_id == device_b_sensor.unique_id
    assert dewpoints[0].entity_id == device_b_dewpoint
    assert list(mock_config_entry.runtime_data.active_sensors.values()) == [
        device_b_sensor
    ]


async def test_registry_listener_and_source_listener_stop_on_unload(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Stop registry and source listeners when the sensor platform unloads."""
    mock_config_entry.add_to_hass(hass)
    device_id, temperature_entity, humidity_entity = create_source_device(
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
    await setup_integration(hass, mock_config_entry)
    dewpoint = get_dew_point_entity(entity_registry)

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get(dewpoint.entity_id)
    assert state is not None
    assert state.state == STATE_UNAVAILABLE

    hass.states.async_set(temperature_entity, "21")
    create_source_entity(
        hass,
        mock_config_entry,
        unique_id="unload-second-temperature",
        device_id=device_id,
        device_class=SensorDeviceClass.TEMPERATURE,
        unit=UnitOfTemperature.CELSIUS,
        value="21",
    )
    await hass.async_block_till_done()

    assert entity_registry.async_get(dewpoint.entity_id) is not None
    state = hass.states.get(dewpoint.entity_id)
    assert state is not None
    assert state.state == STATE_UNAVAILABLE
