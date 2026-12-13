"""Sensor platform for Esmark integration."""

import logging
from datetime import date

from homeassistant.components.sensor import SensorEntity, SensorDeviceClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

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


class EsmarkSensorBase(SensorEntity):
    """Base class for Esmark sensors."""

    def __init__(self, coordinator: EsmarkDataUpdateCoordinator, lodging_id: int):
        """Initialize sensor."""
        self.coordinator = coordinator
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

    async def async_added_to_hass(self) -> None:
        """When entity is added to hass."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self.coordinator.async_add_listener(self.async_write_ha_state)
        )


class EsmarkNextArrivalSensor(EsmarkSensorBase):
    """Sensor for next arrival date."""

    _attr_device_class = SensorDeviceClass.DATE
    _attr_unique_id_suffix = "next_arrival"

    def __init__(self, coordinator: EsmarkDataUpdateCoordinator, lodging_id: int):
        """Initialize sensor."""
        super().__init__(coordinator, lodging_id)
        self._attr_unique_id = f"esmark_{lodging_id}_next_arrival"
        self._attr_name = f"Esmark {lodging_id} – Næste ankomst"

    @property
    def native_value(self) -> date | None:
        """Return next arrival date."""
        return self.coordinator.get_next_arrival(self.lodging_id)


class EsmarkNextDepartureSensor(EsmarkSensorBase):
    """Sensor for next departure date."""

    _attr_device_class = SensorDeviceClass.DATE
    _attr_unique_id_suffix = "next_departure"

    def __init__(self, coordinator: EsmarkDataUpdateCoordinator, lodging_id: int):
        """Initialize sensor."""
        super().__init__(coordinator, lodging_id)
        self._attr_unique_id = f"esmark_{lodging_id}_next_departure"
        self._attr_name = f"Esmark {lodging_id} – Næste afrejse"

    @property
    def native_value(self) -> date | None:
        """Return next departure date."""
        return self.coordinator.get_next_departure(self.lodging_id)
