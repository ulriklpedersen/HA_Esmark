"""Data update coordinator for Esmark integration."""

import logging
from datetime import datetime, date, timedelta
from typing import Any, Dict, List, Optional

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import EsmarkAPI, EsmarkAuthenticationError
from .const import CONF_LODGING_IDS, DEFAULT_SCAN_INTERVAL
from .models import Property, RentalSummary, Reservation, Blocking

_LOGGER = logging.getLogger(__name__)


class EsmarkDataUpdateCoordinator(DataUpdateCoordinator):
    """Coordinator to manage Esmark API data updates."""

    def __init__(
        self,
        hass: HomeAssistant,
        api: EsmarkAPI,
        email: str,
        password: str,
        config_entry: ConfigEntry,
    ):
        """Initialize coordinator.

        Args:
            hass: Home Assistant instance
            api: Esmark API client
            email: Esmark account email
            password: Esmark account password
            config_entry: Config entry
        """
        super().__init__(
            hass,
            _LOGGER,
            name="Esmark",
            config_entry=config_entry,
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
        )

        self.api = api
        self.email = email
        self.password = password
        self.config_entry = config_entry

        self.properties: Dict[int, Property] = {}
        self.rental_summaries: Dict[int, Dict[int, RentalSummary]] = {}
        self.creditor_id: Optional[int] = None
        self.available_years: Dict[int, List[int]] = {}

    async def _async_update_data(self) -> Dict:
        """Fetch data from Esmark API."""
        try:
            # Login and get session info
            if not self.api._bearer_token:
                _LOGGER.debug("Authenticating with Esmark...")
                try:
                    session_info = await self.api.login(
                        self.email,
                        self.password,
                    )
                    self.creditor_id = session_info.creditor_id
                    lodging_ids = session_info.lodging_ids
                except EsmarkAuthenticationError as err:
                    raise ConfigEntryAuthFailed("Esmark credentials were rejected") from err
                except Exception as err:
                    _LOGGER.error("Failed to authenticate with Esmark: %s", err)
                    raise UpdateFailed(f"Authentication failed: {err}") from err
            else:
                # Verify session is still valid
                try:
                    user_info = await self.api.whoami()
                    lodging_ids = self._extract_lodgings(user_info)
                except aiohttp.ClientResponseError as err:
                    if err.status != 401:
                        raise
                    _LOGGER.debug("Session validation failed, re-authenticating: %s", err)
                    try:
                        session_info = await self.api.login(
                            self.email,
                            self.password,
                        )
                        self.creditor_id = session_info.creditor_id
                        lodging_ids = session_info.lodging_ids
                    except EsmarkAuthenticationError as reauth_err:
                        raise ConfigEntryAuthFailed(
                            "Esmark credentials were rejected"
                        ) from reauth_err
                    except Exception as reauth_err:
                        _LOGGER.error("Re-authentication failed: %s", reauth_err)
                        raise UpdateFailed(f"Re-authentication failed: {reauth_err}") from reauth_err

            # Validate and normalize lodging_ids
            if isinstance(lodging_ids, dict):
                # If API returns dict, extract keys
                lodging_ids = list(lodging_ids.keys())
                _LOGGER.debug("Converted lodging_ids dict to list: %s", lodging_ids)
            
            if not isinstance(lodging_ids, list):
                raise UpdateFailed("Invalid property list returned by Esmark")
            
            # Ensure all lodging IDs are integers
            try:
                lodging_ids = [int(lid) if isinstance(lid, str) else lid for lid in lodging_ids]
            except (ValueError, TypeError) as err:
                raise UpdateFailed(f"Invalid lodging ID format: {err}") from err
            
            if set(lodging_ids) != set(self.config_entry.data.get(CONF_LODGING_IDS, [])):
                self.hass.config_entries.async_update_entry(
                    self.config_entry,
                    data={**self.config_entry.data, CONF_LODGING_IDS: lodging_ids},
                )

            # Create property objects
            for lodging_id in lodging_ids:
                if lodging_id not in self.properties:
                    self.properties[lodging_id] = Property(lodging_id=lodging_id)

            # Fetch available calendar years for each property
            self.available_years = {}
            for lodging_id in lodging_ids:
                try:
                    years_dict = await self.api.has_calendar(lodging_id)
                    
                    # Validate that years_dict is a dict
                    if not isinstance(years_dict, dict):
                        _LOGGER.warning(
                            "Invalid years_dict type for lodging %s: expected dict, got %s",
                            lodging_id,
                            type(years_dict).__name__,
                        )
                        # Fallback: use current and next year
                        current_year = datetime.now().year
                        self.available_years[lodging_id] = [current_year, current_year + 1]
                        continue
                    
                    # Filter to years that have calendar data
                    available = [int(year) for year, has_cal in years_dict.items() if has_cal]
                    self.available_years[lodging_id] = sorted(available)
                    _LOGGER.debug(
                        "Available calendar years for lodging %s: %s",
                        lodging_id,
                        available,
                    )
                except Exception as err:
                    _LOGGER.warning("Failed to fetch calendar years for lodging %s: %s", lodging_id, err)
                    # Fallback: use current and next year
                    current_year = datetime.now().year
                    self.available_years[lodging_id] = [current_year, current_year + 1]

            # Fetch rental summary for available years
            self.rental_summaries = {}
            for lodging_id in lodging_ids:
                self.rental_summaries[lodging_id] = {}
                years_to_fetch = self.available_years.get(lodging_id, [])
                
                # Validate years_to_fetch is a list
                if not isinstance(years_to_fetch, list):
                    _LOGGER.error(
                        "Invalid years list for lodging %s: expected list, got %s. Using fallback.",
                        lodging_id,
                        type(years_to_fetch).__name__,
                    )
                    current_year = datetime.now().year
                    years_to_fetch = [current_year, current_year + 1]
                
                for year in years_to_fetch:
                    # Validate year is an integer
                    if not isinstance(year, int):
                        try:
                            year = int(year)
                        except (ValueError, TypeError):
                            _LOGGER.warning("Skipping invalid year for lodging %s: %s", lodging_id, year)
                            continue
                    
                    try:
                        summary = await self.api.rental_summary(lodging_id, year)
                        self.rental_summaries[lodging_id][year] = summary
                        _LOGGER.debug(
                            "Fetched rental summary for lodging %s year %s: %d reservations, %d blockings",
                            lodging_id,
                            year,
                            len(summary.reservations),
                            len(summary.blockings),
                        )
                    except Exception as err:
                        _LOGGER.warning(
                            "Failed to fetch rental summary for lodging %s year %s: %s",
                            lodging_id,
                            year,
                            err,
                        )
                        self.rental_summaries[lodging_id][year] = RentalSummary(
                            year=year,
                            creditor_id=self.creditor_id or 0,
                            property_id=lodging_id,
                        )

            _LOGGER.debug("Successfully updated data for %d properties", len(self.properties))

            return {
                "properties": self.properties,
                "rental_summaries": self.rental_summaries,
                "creditor_id": self.creditor_id,
            }

        except (ConfigEntryAuthFailed, UpdateFailed):
            # Re-raise UpdateFailed exceptions
            raise
        except Exception as err:
            _LOGGER.error("Error updating Esmark data: %s", err)
            raise UpdateFailed(f"Error communicating with Esmark API: {err}") from err

    def _extract_lodgings(self, user_info: Any) -> Any:
        """Extract lodging IDs from a whoami payload of varying shape."""
        if isinstance(user_info, list):
            user_info = next((i for i in user_info if isinstance(i, dict)), {})
        details = user_info.get("details") if isinstance(user_info, dict) else None
        if isinstance(details, list):
            details = next((d for d in details if isinstance(d, dict)), {})
        lodgings = details.get("lodgings") if isinstance(details, dict) else None
        if lodgings is None:
            _LOGGER.debug("Unexpected whoami payload (%s); using stored lodging IDs", type(user_info).__name__)
            return list(self.config_entry.data.get(CONF_LODGING_IDS, []))
        return lodgings

    def get_current_reservations(self, lodging_id: int) -> List[Reservation]:
        """Get reservations for a property that are currently active or upcoming.
        
        Only includes confirmed reservations with valid dates where 
        departure_date >= today.
        """
        reservations = []
        today = datetime.now().date()

        for year_data in self.rental_summaries.get(lodging_id, {}).values():
            for reservation in year_data.reservations:
                # Skip reservations with missing dates
                if reservation.departure_date is None or reservation.arrival_date is None:
                    _LOGGER.debug(
                        "Skipping reservation %s with missing dates (arrival=%s, departure=%s)",
                        reservation.id,
                        reservation.arrival_date,
                        reservation.departure_date,
                    )
                    continue
                # Include confirmed reservations from today onwards
                if reservation.is_confirmed and reservation.departure_date >= today:
                    reservations.append(reservation)

        return sorted(reservations, key=lambda r: r.arrival_date)

    def get_current_blockings(self, lodging_id: int) -> List[Blocking]:
        """Get active blockings for a property.
        
        Only includes blockings with valid dates where end_date >= today
        and is_owner_blocking is True.
        """
        blockings = []
        today = datetime.now().date()

        for year_data in self.rental_summaries.get(lodging_id, {}).values():
            for blocking in year_data.blockings:
                # Skip blockings with missing dates
                if blocking.end_date is None or blocking.start_date is None:
                    _LOGGER.debug(
                        "Skipping blocking %s with missing dates (start=%s, end=%s)",
                        blocking.id,
                        blocking.start_date,
                        blocking.end_date,
                    )
                    continue
                # Include only active blockings (not historical)
                if blocking.end_date >= today and blocking.is_owner_blocking:
                    blockings.append(blocking)

        return sorted(blockings, key=lambda b: b.start_date)

    def get_all_reservations(self, lodging_id: int) -> List[Reservation]:
        """Get all reservations (both confirmed/rentals and private/personal).
        
        Includes both confirmed rentals (is_confirmed=True) and private 
        reservations (is_confirmed=False) with valid dates where departure_date >= today.
        """
        reservations = []
        today = datetime.now().date()

        for year_data in self.rental_summaries.get(lodging_id, {}).values():
            for reservation in year_data.reservations:
                # Skip reservations with missing dates
                if reservation.departure_date is None or reservation.arrival_date is None:
                    continue
                # Include all reservations from today onwards
                if reservation.departure_date >= today:
                    reservations.append(reservation)

        return sorted(reservations, key=lambda r: r.arrival_date)

    def get_all_blockings(self, lodging_id: int) -> List[Blocking]:
        """Get all blockings (both owner blockings and private blockings).
        
        Includes both owner blockings (is_owner_blocking=True) and private
        blockings (is_owner_blocking=False) with valid dates where end_date >= today.
        """
        blockings = []
        today = datetime.now().date()

        for year_data in self.rental_summaries.get(lodging_id, {}).values():
            for blocking in year_data.blockings:
                # Skip blockings with missing dates
                if blocking.end_date is None or blocking.start_date is None:
                    continue
                # Include all blockings from today onwards
                if blocking.end_date >= today:
                    blockings.append(blocking)

        return sorted(blockings, key=lambda b: b.start_date)

    def get_next_arrival(self, lodging_id: int) -> Optional[date]:
        """Get the next upcoming arrival date (not currently occupied).
        
        Returns the arrival date of the next guest that hasn't yet arrived.
        Returns None if no future arrivals are scheduled.
        """
        today = date.today()
        reservations = self.get_current_reservations(lodging_id)
        
        # Find the first reservation with an arrival date in the future
        for reservation in reservations:
            if reservation.arrival_date and reservation.arrival_date > today:
                return reservation.arrival_date
        
        return None

    def get_next_departure(self, lodging_id: int) -> Optional[datetime]:
        """Get the next departure date for a property."""
        reservations = self.get_current_reservations(lodging_id)
        if reservations:
            return reservations[0].departure_date
        return None

    def is_currently_rented(self, lodging_id: int) -> bool:
        """Check if property is currently rented."""
        today = datetime.now().date()
        reservations = self.get_current_reservations(lodging_id)

        for reservation in reservations:
            # Defensive check (should not be needed after filtering in get_current_reservations)
            if reservation.arrival_date is None or reservation.departure_date is None:
                continue
            if reservation.arrival_date <= today < reservation.departure_date:
                return True

        return False

    def is_currently_blocked(self, lodging_id: int) -> bool:
        """Check if property is currently owner-blocked."""
        today = datetime.now().date()
        blockings = self.get_current_blockings(lodging_id)

        for blocking in blockings:
            # Defensive check (should not be needed after filtering in get_current_blockings)
            if blocking.start_date is None or blocking.end_date is None:
                continue
            if blocking.start_date <= today < blocking.end_date:
                return True

        return False
