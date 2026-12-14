"""Calendar platform for Esmark integration."""

import logging
from datetime import datetime, date
from typing import Any

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import EsmarkDataUpdateCoordinator
from .const import (
    DOMAIN,
    EVENT_TYPE_BOOKING,
    EVENT_TYPE_OWNER_BLOCKING,
    EVENT_TYPE_PRIVATE_RESERVATION,
    EVENT_TYPE_PRIVATE_BLOCKING,
)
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


class EsmarkCalendar(CoordinatorEntity, CalendarEntity):
    """Esmark calendar entity."""

    def __init__(self, coordinator: EsmarkDataUpdateCoordinator, lodging_id: int):
        """Initialize calendar."""
        super().__init__(coordinator)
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

    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: date,
        end_date: date,
    ) -> list[CalendarEvent]:
        """Get calendar events in a date range (rentals, private reservations, and blockings)."""
        events = []

        # Ensure start_date and end_date are date objects (Home Assistant may pass datetime)
        if hasattr(start_date, 'date'):
            start_date = start_date.date()
        if hasattr(end_date, 'date'):
            end_date = end_date.date()

        # Get all reservations (both confirmed/rentals and private/personal)
        all_reservations = self.coordinator.get_all_reservations(self.lodging_id)
        for reservation in all_reservations:
            # Skip if dates are None
            if reservation.departure_date is None or reservation.arrival_date is None:
                continue
            if (reservation.departure_date > start_date and reservation.arrival_date < end_date):
                # Determine event type based on reservation confirmation status
                if reservation.is_confirmed:
                    event_type = EVENT_TYPE_BOOKING
                    summary = f"🏠 {EVENT_TYPE_BOOKING}"
                else:
                    event_type = EVENT_TYPE_PRIVATE_RESERVATION
                    summary = f"🔒 {EVENT_TYPE_PRIVATE_RESERVATION}"
                
                events.append(
                    CalendarEvent(
                        summary=summary,
                        start=reservation.arrival_date,
                        end=reservation.departure_date,
                        description=f"{event_type} ID: {reservation.id}",
                    )
                )

        # Get all blockings (both owner blockings and private blockings)
        all_blockings = self.coordinator.get_all_blockings(self.lodging_id)
        for blocking in all_blockings:
            # Skip if dates are None
            if blocking.end_date is None or blocking.start_date is None:
                continue
            if blocking.end_date > start_date and blocking.start_date < end_date:
                # Determine event type based on blocking type
                if blocking.is_owner_blocking:
                    event_type = EVENT_TYPE_OWNER_BLOCKING
                    summary = f"🚫 {EVENT_TYPE_OWNER_BLOCKING}"
                else:
                    event_type = EVENT_TYPE_PRIVATE_BLOCKING
                    summary = f"⛔ {EVENT_TYPE_PRIVATE_BLOCKING}"
                
                # Include note in description if present
                desc = f"{event_type} ID: {blocking.id}"
                if blocking.note:
                    desc += f" - {blocking.note}"
                
                events.append(
                    CalendarEvent(
                        summary=summary,
                        start=blocking.start_date,
                        end=blocking.end_date,
                        description=desc,
                    )
                )

        return events

    @property
    def event(self) -> CalendarEvent | None:
        """Return next upcoming event (rental, private reservation, or blocking)."""
        # Get all reservations (both confirmed and private)
        all_reservations = self.coordinator.get_all_reservations(self.lodging_id)
        # Get all blockings (both owner and private)
        all_blockings = self.coordinator.get_all_blockings(self.lodging_id)
        
        # Find the earliest event among all types
        earliest_event = None
        earliest_start = None

        # Check reservations
        for reservation in all_reservations:
            if reservation.arrival_date is None or reservation.departure_date is None:
                continue
            if earliest_start is None or reservation.arrival_date < earliest_start:
                earliest_start = reservation.arrival_date
                # Determine event type based on confirmation status
                if reservation.is_confirmed:
                    summary = f"🏠 {EVENT_TYPE_BOOKING}"
                    event_type = EVENT_TYPE_BOOKING
                else:
                    summary = f"🔒 {EVENT_TYPE_PRIVATE_RESERVATION}"
                    event_type = EVENT_TYPE_PRIVATE_RESERVATION
                
                earliest_event = CalendarEvent(
                    summary=summary,
                    start=reservation.arrival_date,
                    end=reservation.departure_date,
                    description=f"{event_type} ID: {reservation.id}",
                )

        # Check blockings
        for blocking in all_blockings:
            if blocking.start_date is None or blocking.end_date is None:
                continue
            if earliest_start is None or blocking.start_date < earliest_start:
                earliest_start = blocking.start_date
                # Determine event type based on blocking type
                if blocking.is_owner_blocking:
                    summary = f"🚫 {EVENT_TYPE_OWNER_BLOCKING}"
                    event_type = EVENT_TYPE_OWNER_BLOCKING
                else:
                    summary = f"⛔ {EVENT_TYPE_PRIVATE_BLOCKING}"
                    event_type = EVENT_TYPE_PRIVATE_BLOCKING
                
                earliest_event = CalendarEvent(
                    summary=summary,
                    start=blocking.start_date,
                    end=blocking.end_date,
                    description=f"{event_type} ID: {blocking.id}",
                )

        return earliest_event
