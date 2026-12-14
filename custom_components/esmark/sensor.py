"""Sensor platform for Esmark integration."""

import logging
from datetime import date

from homeassistant.components.sensor import SensorEntity, SensorDeviceClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import EsmarkDataUpdateCoordinator
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up sensor entities."""
    coordinator = hass.data[DOMAIN][config_entry.entry_id]["coordinator"]

    entities = []
    for lodging_id in coordinator.properties.keys():
        entities.append(EsmarkNextArrivalSensor(coordinator, lodging_id))
        entities.append(EsmarkNextDepartureSensor(coordinator, lodging_id))

    async_add_entities(entities)


class EsmarkSensorBase(CoordinatorEntity, SensorEntity):
    """Base class for Esmark sensors."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: EsmarkDataUpdateCoordinator, lodging_id: int):
        """Initialize sensor."""
        super().__init__(coordinator)
        self.lodging_id = lodging_id

    @property
    def device_info(self) -> dict:
        """Return device information."""
        return {
            "identifiers": {(DOMAIN, f"esmark_{self.lodging_id}")},
            "name": f"Esmark {self.lodging_id}",
            "manufacturer": "Esmark",
            "model": "Vacation Rental",
        }

    @property
    def should_poll(self) -> bool:
        """No polling needed; coordinator handles updates."""
        return False


class EsmarkNextArrivalSensor(EsmarkSensorBase):
    """Sensor for next arrival date."""

    _attr_device_class = SensorDeviceClass.DATE
    _attr_unique_id_suffix = "next_arrival"
    _attr_translation_key = "next_arrival"
    _attr_icon = "mdi:home-import-outline"

    def __init__(self, coordinator: EsmarkDataUpdateCoordinator, lodging_id: int):
        """Initialize sensor."""
        super().__init__(coordinator, lodging_id)
        self._attr_unique_id = f"esmark_{lodging_id}_next_arrival"

    @property
    def native_value(self) -> date | None:
        """Return next arrival date."""
        return self.coordinator.get_next_arrival(self.lodging_id)


class EsmarkNextDepartureSensor(EsmarkSensorBase):
    """Sensor for next departure date."""

    _attr_device_class = SensorDeviceClass.DATE
    _attr_unique_id_suffix = "next_departure"
    _attr_translation_key = "next_departure"
    _attr_icon = "mdi:home-export-outline"

    def __init__(self, coordinator: EsmarkDataUpdateCoordinator, lodging_id: int):
        """Initialize sensor."""
        super().__init__(coordinator, lodging_id)
        self._attr_unique_id = f"esmark_{lodging_id}_next_departure"

    @property
    def native_value(self) -> date | None:
        """Return next departure date."""
        return self.coordinator.get_next_departure(self.lodging_id)
