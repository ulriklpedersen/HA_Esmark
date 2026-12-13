"""Calendar platform for Esmark integration."""

import logging
from datetime import datetime, date
from typing import Any

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import EsmarkDataUpdateCoordinator
from .const import DOMAIN, EVENT_TYPE_BOOKING, EVENT_TYPE_OWNER_BLOCKING
from .models import Reservation, Blocking

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up calendar entities."""
    coordinator = hass.data[DOMAIN][config_entry.entry_id]["coordinator"]

    entities = []
    for lodging_id in coordinator.properties.keys():
        entities.append(EsmarkCalendar(coordinator, lodging_id))

    async_add_entities(entities)


class EsmarkCalendar(CalendarEntity):
    """Esmark calendar entity."""

    def __init__(self, coordinator: EsmarkDataUpdateCoordinator, lodging_id: int):
        """Initialize calendar."""
        self.coordinator = coordinator
        self.lodging_id = lodging_id
        self._attr_unique_id = f"esmark_calendar_{lodging_id}"
        self._attr_name = f"Esmark {lodging_id}"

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

    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: date,
        end_date: date,
    ) -> list[CalendarEvent]:
        """Get calendar events in a date range."""
        events = []

        # Get reservations
        reservations = self.coordinator.get_current_reservations(self.lodging_id)
        for reservation in reservations:
            # Skip if dates are None
            if reservation.departure_date is None or reservation.arrival_date is None:
                continue
            if reservation.departure_date > start_date and reservation.arrival_date < end_date:
                events.append(
                    CalendarEvent(
                        summary=f"{EVENT_TYPE_BOOKING}",
                        start=reservation.arrival_date,
                        end=reservation.departure_date,
                        description=f"Reservation ID: {reservation.id}",
                    )
                )

        # Get blockings
        blockings = self.coordinator.get_current_blockings(self.lodging_id)
        for blocking in blockings:
            # Skip if dates are None
            if blocking.end_date is None or blocking.start_date is None:
                continue
            if blocking.end_date > start_date and blocking.start_date < end_date:
                events.append(
                    CalendarEvent(
                        summary=EVENT_TYPE_OWNER_BLOCKING,
                        start=blocking.start_date,
                        end=blocking.end_date,
                        description=f"Owner blocking ID: {blocking.id}",
                    )
                )

        return events

    @property
    def event(self) -> CalendarEvent | None:
        """Return next upcoming event."""
        reservations = self.coordinator.get_current_reservations(self.lodging_id)
        if reservations:
            reservation = reservations[0]
            # Defensive check for None dates
            if reservation.arrival_date is not None and reservation.departure_date is not None:
                return CalendarEvent(
                    summary=EVENT_TYPE_BOOKING,
                    start=reservation.arrival_date,
                    end=reservation.departure_date,
                    description=f"Reservation ID: {reservation.id}",
                )

        blockings = self.coordinator.get_current_blockings(self.lodging_id)
        if blockings:
            blocking = blockings[0]
            # Defensive check for None dates
            if blocking.start_date is not None and blocking.end_date is not None:
                return CalendarEvent(
                    summary=EVENT_TYPE_OWNER_BLOCKING,
                    start=blocking.start_date,
                    end=blocking.end_date,
                    description=f"Owner blocking ID: {blocking.id}",
                )

        return None
