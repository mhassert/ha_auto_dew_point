"""Automatically created dew point sensors for Zigbee2MQTT devices."""

import logging
import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, override

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry, HomeAssistantError
from homeassistant.const import (
    PERCENTAGE,
    EntityStateAttribute,
    Platform,
    UnitOfTemperature,
)
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HomeAssistant,
    callback,
)
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event

from .const import DOMAIN

if TYPE_CHECKING:
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

_LOGGER = logging.getLogger(__name__)


def get_domain_devclass_and_unit(
    hass: HomeAssistant, entry: er.RegistryEntry
) -> tuple[str, str | None, str | None]:
    """Get domain, device_class and unit_of_measurement for an entity."""
    # The device class is read from the state, then from entity.device_class,
    # and finally from entity.original_device_class.
    # See homeassistant.helpers.entity.get_device_class()
    # and homeassistant.helpers.get_unit_of_measurement()
    if state := hass.states.get(entry.entity_id):
        return (
            state.domain,
            state.attributes.get(EntityStateAttribute.DEVICE_CLASS),
            state.attributes.get(EntityStateAttribute.UNIT_OF_MEASUREMENT),
        )

    return (
        entry.domain,
        entry.device_class or entry.original_device_class,
        entry.unit_of_measurement,
    )


def is_temperature_sensor(hass: HomeAssistant, entity: er.RegistryEntry) -> bool:
    """Check if the entity is a temperature sensor."""
    domain, device_class, unit = get_domain_devclass_and_unit(hass, entity)
    return (
        domain == Platform.SENSOR
        and device_class == SensorDeviceClass.TEMPERATURE
        and unit in (UnitOfTemperature.CELSIUS, UnitOfTemperature.FAHRENHEIT)
    )


def is_humidity_sensor(hass: HomeAssistant, entity: er.RegistryEntry) -> bool:
    """Check if the entity is a humidity sensor."""
    domain, device_class, unit = get_domain_devclass_and_unit(hass, entity)
    return (
        domain == Platform.SENSOR
        and device_class == SensorDeviceClass.HUMIDITY
        and unit == PERCENTAGE
    )


def is_valid_source(hass: HomeAssistant, entity: er.RegistryEntry) -> bool:
    """Check if the entity is a valid source entity."""
    # Ignore disabled entities and those without a device.
    return (
        not entity.disabled
        and entity.device_id is not None
        and (is_temperature_sensor(hass, entity) or is_humidity_sensor(hass, entity))
    )


@dataclass
class RuntimeData:
    """Runtime state."""

    async_add_entities: AddConfigEntryEntitiesCallback

    active_sensors: dict[str, AutoDewPointSensor] = field(default_factory=dict)

    # Mapping from entity_id to either the id of a device that is blocked by this entity
    # or to an active sensor that uses this entity as a source.
    # Blocked means that this device currently does not get a dew point sensor because
    # its source entities are ambiguous and this entity is one of them.
    entity2device_or_sensor: dict[str, tuple[str | None, AutoDewPointSensor | None]] = (
        field(default_factory=dict)
    )

    def add_active_sensor(self, dewpoint: AutoDewPointSensor) -> None:
        """Add a dew point sensor."""
        self.async_add_entities(
            [dewpoint],
            update_before_add=True,
        )
        if dewpoint.unique_id:
            self.active_sensors[dewpoint.unique_id] = dewpoint
        self.entity2device_or_sensor[dewpoint.temperature_entity_id] = (None, dewpoint)
        self.entity2device_or_sensor[dewpoint.humidity_entity_id] = (None, dewpoint)

    def remove_active_sensor(
        self, hass: HomeAssistant, dewpoint: AutoDewPointSensor
    ) -> None:
        """Remove a dew point sensor from the registry and active_sensors."""
        self.forget_active_sensor(dewpoint)
        entity_reg = er.async_get(hass)
        entity_reg.async_remove(dewpoint.entity_id)

    def forget_active_sensor(self, dewpoint: AutoDewPointSensor) -> None:
        """Remove a dew point sensor from the in-memory runtime data."""
        if dewpoint.unique_id:
            self.active_sensors.pop(dewpoint.unique_id, None)
        for source_entity_id in (
            dewpoint.temperature_entity_id,
            dewpoint.humidity_entity_id,
        ):
            mapping = self.entity2device_or_sensor.get(source_entity_id)
            if mapping is not None and mapping[1] is dewpoint:
                self.entity2device_or_sensor.pop(source_entity_id)

    def add_blocking_entities(self, entity_ids: list[str], device_id: str) -> None:
        """Register entities as blockers for the device."""
        for entity_id in entity_ids:
            self.entity2device_or_sensor[entity_id] = (device_id, None)

    def remove_entity(
        self, hass: HomeAssistant, entity_id: str, devices_to_scan: set[str]
    ) -> None:
        """
        Handle a removed entity and its effect on dew point sensors.

        IDs of devices that should be scanned later are added to devices_to_scan.
        """
        # Find an active sensor using this entity as source or a blocked device.
        blocked_device_id, active_dewpoint = self.entity2device_or_sensor.pop(
            entity_id, (None, None)
        )
        # Only one of both can be present.
        # Otherwise the entity was not tracked.
        if active_dewpoint:
            # If there was an active dew point sensor, remove it.
            self.remove_active_sensor(hass, active_dewpoint)
        elif blocked_device_id:
            devices_to_scan.add(blocked_device_id)

    def add_entity(
        self,
        hass: HomeAssistant,
        entity_entry: er.RegistryEntry,
        devices_to_scan: set[str],
    ) -> None:
        """
        Handle a newly added entity.

        IDs of devices that should be scanned later are added to devices_to_scan.
        """
        # Use the same conditions as in scan_device()!
        if not is_valid_source(hass, entity_entry):
            return

        # Find an existing dew point sensor for that device for removal.
        if dewpoint := next(
            (
                sensor
                for sensor in self.active_sensors.values()
                if sensor.target_device_id == entity_entry.device_id
            ),
            None,
        ):
            self.remove_active_sensor(hass, dewpoint)

        # Scan the device again, now that it has a new source entity.
        # Call devices_to_scan also when an active sensor was removed above.
        # The device is now blocked and all blocking sources,
        # not only the new entity have to be tracked.
        if entity_entry.device_id:
            devices_to_scan.add(entity_entry.device_id)

    def update_entity(
        self,
        hass: HomeAssistant,
        entity: er.RegistryEntry,
        old_entity_id: str,
        changes: dict[str, Any],
        devices_to_scan: set[str],
    ) -> None:
        """
        Handle update of an existing entity.

        Updates come down to the following cases in that order:
        - an entity becoming invalid has the same effect as a "remove".
        - a move between devices is like "remove"+"create"
        - an entity becoming valid is like "create".
        - otherwise the entity was and is valid and keeps its tracking state:
          - if it was blocking a device, it still does.
          - if it is part of an active sensor, it stays.
          - in both cases we have to check for entity_id renames and
            process them.
        """
        entity_id = entity.entity_id

        if not is_valid_source(hass, entity):
            # Entity not valid after the update (or never was).
            # Handle like "remove".
            # In case of an entity_id rename, use old_entity_id here.
            self.remove_entity(hass, old_entity_id, devices_to_scan)
            return

        if changes.get("device_id"):
            # Special case: Moved between devices. Handle it like remove+create,
            # because this changes the unique_id of the derived sensor.
            # In case of an entity_id rename, use old_entity_id here.
            self.remove_entity(hass, old_entity_id, devices_to_scan)
            self.add_entity(hass, entity, devices_to_scan)
            return

        # Find an active sensor using this entity as source or a
        # blocked device.
        # In case of an entity_id rename, use old_entity_id here.
        if tracked_state := self.entity2device_or_sensor.pop(old_entity_id, None):
            # Put tracking state back into the dict using the current entity_id.
            # If there was a rename, this handles it for the runtime_data.
            self.entity2device_or_sensor[entity_id] = tracked_state

            if (active_dewpoint := tracked_state[1]) and entity_id != old_entity_id:
                # If there is an active sensor and entity_id was renamed,
                # notify it of the rename.
                active_dewpoint.rename_source(old_entity_id, entity_id)
        else:
            # The entity was not tracked and was therefore invalid before the update.
            # Handle it like "create".
            self.add_entity(hass, entity, devices_to_scan)


type DewPointConfigEntry = ConfigEntry[RuntimeData]


# HA-Hook
async def async_setup_entry(
    hass: HomeAssistant,
    entry: DewPointConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensor platform from a config entry."""
    runtime_data = RuntimeData(async_add_entities)
    entry.runtime_data = runtime_data

    @callback
    def _handle_entity_registry_updated(
        event: Event[er.EventEntityRegistryUpdatedData],
    ) -> None:
        """React to newly registered and changed entities."""
        entity_reg = er.async_get(hass)

        entity_id = event.data["entity_id"]
        action = event.data["action"]

        # There are several scenarios in which an entity modification affects whether
        # a device has a dew point sensor:
        # If a device gains an additional suitable source entity, that could either
        # allow for a dew point sensor to become available or make the sources ambiguous
        # and therefore invalidate an existing dew point sensor.
        # (The entity can be created, enabled, moved from another device, or become
        # suitable by an update of its properties (device_class, unit))
        # If a device loses a suitable source entity, that could either invalidate an
        # existing dew point sensor or resolve an ambiguity and create a new one.
        # (The entity can be removed, disabled, moved to another device, or become
        # unsuitable by an update of its properties (device_class, unit, etc.))

        devices_to_scan: set[str] = set()

        if action == "remove":
            # At this point, the entity is already removed from the registry, so we
            # cannot get its device_id or properties anymore.
            # We need to rely on our runtime_data.
            # Unrelated entities and dew point sensors are implicitly ignored because
            # they are never in runtime_data.
            runtime_data.remove_entity(hass, entity_id, devices_to_scan)
            # A user can also remove the generated dew point entity itself. Its
            # registry event arrives after the entry has been deleted, so find it
            # from our runtime data and clear its in-memory references only.
            if dewpoint := next(
                (
                    sensor
                    for sensor in runtime_data.active_sensors.values()
                    if sensor.entity_id == entity_id
                ),
                None,
            ):
                runtime_data.forget_active_sensor(dewpoint)
        else:
            # For create and update, we can get the entity from the registry.
            if not (entity_entry := entity_reg.async_get(entity_id)):
                raise HomeAssistantError(f"Unknown entity {entity_id}")  # noqa: EM102, TRY003
            # Ignore our own dew point sensors, which are created with platform=DOMAIN.
            if entity_entry.platform == DOMAIN:
                return

            if action == "create":
                # The device gained a new suitable source entity.
                # This could either allow for a dew point sensor to become available or
                # make the sources ambiguous and therefore invalidate an existing dew
                # point sensor.
                runtime_data.add_entity(hass, entity_entry, devices_to_scan)

            elif action == "update":
                # The entity_id before the update; it differs if the entity was renamed.
                old_entity_id = event.data.get("old_entity_id") or entity_id
                runtime_data.update_entity(
                    hass,
                    entity_entry,
                    old_entity_id,
                    event.data.get("changes") or {},
                    devices_to_scan,
                )

        if devices_to_scan:
            # Schedule a scan of all requested devices.
            async def _scan_later() -> None:
                device_reg = dr.async_get(hass)
                for device_id in devices_to_scan:
                    if device := device_reg.async_get(device_id):
                        scan_device(device, hass, runtime_data)

            # Execute asynchronously so that previous sensors are fully removed
            # and entity_ids are free again before new ones are created.
            # eager_start=False is important, as otherwise the task is
            # executed immediately.
            entry.async_create_task(hass, _scan_later(), eager_start=False)

    entry.async_on_unload(
        hass.bus.async_listen(
            er.EVENT_ENTITY_REGISTRY_UPDATED, _handle_entity_registry_updated
        )
    )
    scan_all_devices(hass, runtime_data)


def scan_all_devices(hass: HomeAssistant, runtime_data: RuntimeData) -> None:
    """Scan all devices and child devices."""
    device_reg = dr.async_get(hass)

    _LOGGER.info("Scanning all devices")
    for device in [*device_reg.devices, *device_reg.child_devices]:
        scan_device(device, hass, runtime_data)


def scan_device(
    device: dr.AnyDeviceEntry,
    hass: HomeAssistant,
    runtime_data: RuntimeData,
) -> None:
    """
    Create a dew point entity for this device.

    Only create it when the device has exactly one source of each type.
    """
    entity_reg = er.async_get(hass)

    _LOGGER.info("Scanning device %s", device.name)

    temperature_entity_ids: list[str] = []
    humidity_entity_ids: list[str] = []
    # Iterate only active entities of this device, ignoring disabled ones.
    # By disabling a temperature or humidity sensor, the user can hide a
    # ambiguous source sensor for this device.
    entities_of_device: list[er.RegistryEntry] = er.async_entries_for_device(
        entity_reg, device.id, include_disabled_entities=False
    )
    for entity in entities_of_device:
        _LOGGER.debug(
            "Scanning entity %s (integration=%s, kind=%s)",
            entity.entity_id,
            entity.platform,
            entity.domain,
        )
        if entity.platform == DOMAIN:
            # The dew point sensor itself is a temperature sensor.
            # Ignore it as a temperature source, if it already exists in the registry.
            # Do not abort, because an active Entity class still needs to be created at
            # runtime.
            _LOGGER.info("Existing dew point sensor %s skipped", entity.entity_id)
            continue

        # Use the same conditions as in add_entity()!
        if is_temperature_sensor(hass, entity):
            temperature_entity_ids.append(entity.entity_id)
        elif is_humidity_sensor(hass, entity):
            humidity_entity_ids.append(entity.entity_id)

    if len(temperature_entity_ids) > 1:
        # Temperature sensors are ambiguous.
        _LOGGER.info(
            "Multiple temperature sensors found: %s, skipping device %s",
            temperature_entity_ids,
            device.name,
        )
        # Remember those entities, as any modifications could resolve the ambiguity.
        runtime_data.add_blocking_entities(temperature_entity_ids, device.id)
        # This device is blocked by the temperature ambiguity.
        # Until it is resolved, the humidity sensors are irrelevant.
        return

    if len(humidity_entity_ids) > 1:
        # Humidity sensors are ambiguous.
        _LOGGER.info(
            "Multiple humidity sensors found: %s, skipping device %s",
            humidity_entity_ids,
            device.name,
        )
        # Remember those entities, as any modifications could resolve the ambiguity.
        runtime_data.add_blocking_entities(humidity_entity_ids, device.id)
        return

    # If exactly one of each kind was found, create the derived sensor.
    if len(temperature_entity_ids) == 1 and len(humidity_entity_ids) == 1:
        create_dew_point_sensor(
            hass,
            device,
            temperature_entity_ids[0],
            humidity_entity_ids[0],
            runtime_data,
        )


def create_dew_point_sensor(
    hass: HomeAssistant,
    device: dr.AnyDeviceEntry,
    temperature_entity_id: str,
    humidity_entity_id: str,
    runtime_data: RuntimeData,
) -> None:
    """Create one dew point entity only when a device has exactly one of each source."""
    entity_reg = er.async_get(hass)

    unique_id = f"{device.id}_dew_point"
    if unique_id in runtime_data.active_sensors:
        _LOGGER.info(
            "Dew point sensor uid is active: %s, skipping device %s",
            unique_id,
            device.name,
        )
        return

    # Manually pre-register the entity with its device ID so it is used when building
    # the entity ID.
    entity_reg.async_get_or_create(
        domain=Platform.SENSOR,
        platform=DOMAIN,
        unique_id=unique_id,
        device_id=device.id,
        has_entity_name=True,
        object_id_base="dewpoint",
        translation_key="dew_point",
    )

    new_sensor = AutoDewPointSensor(
        device.id,
        unique_id,
        temperature_entity_id,
        humidity_entity_id,
    )
    runtime_data.add_active_sensor(new_sensor)


class AutoDewPointSensor(SensorEntity):
    """A dew point sensor attached to the source Zigbee2MQTT device."""

    _attr_has_entity_name = True
    _attr_translation_key = "dew_point"
    _attr_icon = "mdi:water-thermometer"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_suggested_display_precision = 1

    def __init__(
        self,
        device_id: str,
        unique_id: str,
        temperature_entity_id: str,
        humidity_entity_id: str,
    ) -> None:
        """Initialize the calculated dew point sensor."""
        # Home Assistant attributes
        self._attr_unique_id = unique_id
        self._attr_extra_state_attributes = {
            "temperature_entity": temperature_entity_id,
            "humidity_entity": humidity_entity_id,
            "calculation": "Magnus formula",
        }
        self._attr_native_value: float | None = None

        # Custom attributes
        self.temperature_entity_id = temperature_entity_id
        self.humidity_entity_id = humidity_entity_id
        self.target_device_id = device_id
        self._unsub_temperature: CALLBACK_TYPE | None = None
        self._unsub_humidity: CALLBACK_TYPE | None = None

    @override
    async def async_added_to_hass(self) -> None:
        """Listen to both source entities."""
        await super().async_added_to_hass()

        entity_reg = er.async_get(self.hass)
        if self.entity_id is not None:
            entity_reg.async_update_entity(
                self.entity_id,
                device_id=self.target_device_id,
            )

        self._unsub_temperature = async_track_state_change_event(
            self.hass, [self.temperature_entity_id], self._async_source_changed
        )
        self._unsub_humidity = async_track_state_change_event(
            self.hass, [self.humidity_entity_id], self._async_source_changed
        )
        self._update_value()

    @override
    async def async_will_remove_from_hass(self) -> None:
        """Remove source listeners."""
        if self._unsub_temperature:
            self._unsub_temperature()
        if self._unsub_humidity:
            self._unsub_humidity()
        await super().async_will_remove_from_hass()

    def rename_source(self, old_entity_id: str, new_entity_id: str) -> None:
        """Apply renamed entity_id to sources."""
        if old_entity_id == self.temperature_entity_id:
            if self._unsub_temperature:
                self._unsub_temperature()
            self.temperature_entity_id = new_entity_id
            self._attr_extra_state_attributes["temperature_entity"] = new_entity_id
            self._unsub_temperature = async_track_state_change_event(
                self.hass, [self.temperature_entity_id], self._async_source_changed
            )
        elif old_entity_id == self.humidity_entity_id:
            if self._unsub_humidity:
                self._unsub_humidity()
            self.humidity_entity_id = new_entity_id
            self._attr_extra_state_attributes["humidity_entity"] = new_entity_id
            self._unsub_humidity = async_track_state_change_event(
                self.hass, [self.humidity_entity_id], self._async_source_changed
            )

    @callback
    def _async_source_changed(self, _event: Event[EventStateChangedData]) -> None:
        self._update_value()
        self.async_write_ha_state()

    @callback
    def _update_value(self) -> None:
        """Calculate dew point in Celsius using the Magnus approximation."""
        temperature_state = self.hass.states.get(self.temperature_entity_id)
        humidity_state = self.hass.states.get(self.humidity_entity_id)
        try:
            if temperature_state is None or humidity_state is None:
                self._attr_native_value = None
                return
            temperature = float(temperature_state.state)
            temperature_unit = temperature_state.attributes.get(
                EntityStateAttribute.UNIT_OF_MEASUREMENT
            )
            humidity = float(humidity_state.state)
            if not math.isfinite(temperature) or not math.isfinite(humidity):
                self._attr_native_value = None
                return
            max_humidity = 100
            if not 0 < humidity <= max_humidity:
                self._attr_native_value = None
                return
            if temperature_unit == UnitOfTemperature.FAHRENHEIT:
                temperature = (temperature - 32) * 5 / 9

            a, b = 17.62, 243.12
            gamma = math.log(humidity / max_humidity) + (a * temperature) / (
                b + temperature
            )
            self._attr_native_value = round((b * gamma) / (a - gamma), 2)
        except TypeError, ValueError, ZeroDivisionError, OverflowError:
            self._attr_native_value = None
