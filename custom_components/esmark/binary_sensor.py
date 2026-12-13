"""Binary sensor platform for Esmark integration."""

import logging

from homeassistant.components.binary_sensor import BinarySensorEntity, BinarySensorDeviceClass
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
    """Set up binary sensor entities."""
    coordinator = hass.data[DOMAIN][config_entry.entry_id]["coordinator"]

    entities = []
    for lodging_id in coordinator.properties.keys():
        entities.append(EsmarkRentedBinarySensor(coordinator, lodging_id))
        entities.append(EsmarkBlockedBinarySensor(coordinator, lodging_id))

    async_add_entities(entities)


class EsmarkBinarySensorBase(BinarySensorEntity):
    """Base class for Esmark binary sensors."""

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


class EsmarkRentedBinarySensor(EsmarkBinarySensorBase):
    """Binary sensor indicating if property is currently rented."""

    _attr_device_class = BinarySensorDeviceClass.OCCUPANCY

    def __init__(self, coordinator: EsmarkDataUpdateCoordinator, lodging_id: int):
        """Initialize sensor."""
        super().__init__(coordinator, lodging_id)
        self._attr_unique_id = f"esmark_{lodging_id}_rented"
        self._attr_name = f"Esmark {lodging_id} – Udlejet"

    @property
    def is_on(self) -> bool | None:
        """Return if property is currently rented."""
        return self.coordinator.is_currently_rented(self.lodging_id)


class EsmarkBlockedBinarySensor(EsmarkBinarySensorBase):
    """Binary sensor indicating if property is currently owner-blocked."""

    _attr_device_class = BinarySensorDeviceClass.LOCK

    def __init__(self, coordinator: EsmarkDataUpdateCoordinator, lodging_id: int):
        """Initialize sensor."""
        super().__init__(coordinator, lodging_id)
        self._attr_unique_id = f"esmark_{lodging_id}_blocked"
        self._attr_name = f"Esmark {lodging_id} – Ejerblokeret"

    @property
    def is_on(self) -> bool | None:
        """Return if property is currently owner-blocked."""
        return self.coordinator.is_currently_blocked(self.lodging_id)
