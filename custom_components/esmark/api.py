"""API client for Esmark integration."""

import logging
import re
from typing import Optional, Dict, Any
from datetime import datetime

import aiohttp

from .const import (
    AUTH_API_URL,
    LOGIN_OWNER_API_URL,
    LOGIN_PAGE_URL,
    API_REQUEST_TIMEOUT,
    CONF_EMAIL,
    CONF_PASSWORD,
)
from .models import Session, Reservation, Blocking, RentalSummary

_LOGGER = logging.getLogger(__name__)


class EsmarkAPI:
    """API client for Esmark ejerportal."""

    def __init__(self, session: aiohttp.ClientSession):
        """Initialize the API client.

        Args:
            session: aiohttp ClientSession
        """
        self._session = session
        self._bearer_token: Optional[str] = None
        self._creditor_id: Optional[int] = None
        self._x_auth_token: Optional[str] = None

    async def _get_x_auth_token(self) -> str:
        """Fetch X-AUTH-TOKEN from Esmark login page.

        The token is embedded in the page's window.__NUXT__.config.auth.key

        Returns:
            X-AUTH-TOKEN value

        Raises:
            ValueError: Unable to extract token from page
            aiohttp.ClientError: Network error
        """
        if self._x_auth_token:
            return self._x_auth_token

        try:
            async with self._session.get(
                LOGIN_PAGE_URL,
                timeout=aiohttp.ClientTimeout(total=API_REQUEST_TIMEOUT),
            ) as resp:
                resp.raise_for_status()
                html = await resp.text()

                # Extract auth.key from: auth:{host:"...",key:"..."}
                match = re.search(r'auth:\{host:"[^"]+",key:"([^"]+)"\}', html)
                if match:
                    self._x_auth_token = match.group(1)
                    _LOGGER.debug("Successfully extracted X-AUTH-TOKEN from login page")
                    return self._x_auth_token

                raise ValueError("Could not find X-AUTH-TOKEN in login page configuration")

        except aiohttp.ClientError as err:
            _LOGGER.error("Failed to fetch login page for X-AUTH-TOKEN: %s", err)
            raise ValueError(f"Network error fetching X-AUTH-TOKEN: {err}") from err

    async def login(self, email: str, password: str) -> Session:
        """Login to Esmark and obtain authentication tokens.

        Args:
            email: User email/username
            password: User password

        Returns:
            Session object with authentication details

        Raises:
            aiohttp.ClientError: Network or HTTP errors
            ValueError: Invalid response format or credentials
        """
        url = f"{AUTH_API_URL}/login/owner/"
        
        # Fetch X-AUTH-TOKEN from login page
        x_auth_token = await self._get_x_auth_token()
        
        headers = {
            "Content-Type": "application/json",
            "X-AUTH-TOKEN": x_auth_token,
        }

        payload = {
            "captcha": "",
            "email": email,
            "password": password,
        }

        try:
            async with self._session.post(
                url,
                json=payload,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=API_REQUEST_TIMEOUT),
            ) as resp:
                data = await resp.json()

                # Check for API error response
                if resp.status == 401 or data.get("data", {}).get("error") == "Unauthorized":
                    _LOGGER.debug("Login failed - Invalid credentials")
                    raise ValueError("Invalid username or password")

                resp.raise_for_status()

        except aiohttp.ClientError as err:
            _LOGGER.error("API login error: %s", err)
            raise ValueError(f"Network error connecting to Esmark: {err}") from err

        # Parse response
        response_data = data.get("data", {})

        # Check for error in response
        if response_data.get("error"):
            raise ValueError(f"Esmark API error: {response_data.get('error')}")

        self._bearer_token = response_data.get("token")
        creditor_id = response_data.get("specifier")
        lodging_ids = response_data.get("details", {}).get("lodgings", [])

        if not self._bearer_token or not creditor_id:
            raise ValueError("Invalid login response: missing token or creditor_id")

        self._creditor_id = creditor_id

        return Session(
            user_id=response_data.get("id"),
            email=response_data.get("email"),
            token=self._bearer_token,
            creditor_id=creditor_id,
            lodging_ids=lodging_ids,
            permissions=response_data.get("permissions", []),
        )

    async def whoami(self) -> Dict[str, Any]:
        """Verify current session and get user information.

        Returns:
            Dictionary with user information

        Raises:
            aiohttp.ClientError: Network or HTTP errors
        """
        url = f"{AUTH_API_URL}/whoami/"
        headers = self._get_auth_headers()

        try:
            async with self._session.post(
                url,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=API_REQUEST_TIMEOUT),
            ) as resp:
                resp.raise_for_status()
                data = await resp.json()
                return data.get("data", {})
        except aiohttp.ClientError as err:
            _LOGGER.error("API whoami error: %s", err)
            raise

    async def has_calendar(self, lodging_id: int) -> Dict[str, bool]:
        """Get available calendar years for a property.

        Args:
            lodging_id: Property ID

        Returns:
            Dictionary mapping year (string) to availability (bool)

        Raises:
            aiohttp.ClientError: Network or HTTP errors
        """
        url = f"{LOGIN_OWNER_API_URL}/user/has-calendar/?lodging={lodging_id}"
        headers = self._get_auth_headers()

        try:
            async with self._session.get(
                url,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=API_REQUEST_TIMEOUT),
            ) as resp:
                resp.raise_for_status()
                data = await resp.json()
                return data.get("data", {})
        except aiohttp.ClientError as err:
            _LOGGER.error("API has_calendar error for lodging %s: %s", lodging_id, err)
            raise

    async def ownership_start(self, lodging_id: int) -> str:
        """Get property ownership start date.

        Args:
            lodging_id: Property ID

        Returns:
            Start date as string (YYYY-MM-DD format)

        Raises:
            aiohttp.ClientError: Network or HTTP errors
        """
        url = f"{LOGIN_OWNER_API_URL}/lodging/creditor-ownership-start/?lodging={lodging_id}"
        headers = self._get_auth_headers()

        try:
            async with self._session.get(
                url,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=API_REQUEST_TIMEOUT),
            ) as resp:
                resp.raise_for_status()
                data = await resp.json()
                return data.get("data", {}).get("start", "")
        except aiohttp.ClientError as err:
            _LOGGER.error("API ownership_start error for lodging %s: %s", lodging_id, err)
            raise

    async def rental_summary(
        self, lodging_id: int, year: int, creditor_id: Optional[int] = None
    ) -> RentalSummary:
        """Get rental summary (primary data source).

        Args:
            lodging_id: Property ID
            year: Calendar year
            creditor_id: Creditor ID (optional, uses stored value if not provided)

        Returns:
            RentalSummary object with parsed data

        Raises:
            aiohttp.ClientError: Network or HTTP errors
        """
        if creditor_id is None:
            creditor_id = self._creditor_id

        if creditor_id is None:
            raise ValueError("creditor_id not set, call login() first")

        url = f"{LOGIN_OWNER_API_URL}/creditor/rental-summary/?lodging={lodging_id}&year={year}&creditor={creditor_id}"
        headers = self._get_auth_headers()

        try:
            async with self._session.get(
                url,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=API_REQUEST_TIMEOUT),
            ) as resp:
                resp.raise_for_status()
                data = await resp.json()
        except aiohttp.ClientError as err:
            _LOGGER.error(
                "API rental_summary error for lodging %s year %s: %s",
                lodging_id,
                year,
                err,
            )
            raise

        response_data = data.get("data", {})

        # Parse reservations
        reservations = []
        for res_data in response_data.get("Reservations", []):
            try:
                reservation = Reservation(
                    id=str(res_data.get("Id", "")),
                    property_id=lodging_id,
                    arrival_date=self._parse_date(res_data.get("ArrivalDate")),
                    departure_date=self._parse_date(res_data.get("DepartureDate")),
                    status=res_data.get("ReservationStatus", 0),
                    reservation_type=res_data.get("ReservationType"),
                    has_live_bookings=res_data.get("HasLiveBookings", False),
                    has_bookings=res_data.get("HasBookings", False),
                )
                reservations.append(reservation)
            except (ValueError, KeyError) as err:
                _LOGGER.warning("Failed to parse reservation: %s", err)
                continue

        # Parse blockings (only current, not historical)
        blockings = []
        for blocking_data in response_data.get("Blockings", []):
            try:
                blocking = Blocking(
                    id=str(blocking_data.get("Id", "")),
                    property_id=lodging_id,
                    start_date=self._parse_date(blocking_data.get("From")),
                    end_date=self._parse_date(blocking_data.get("To")),
                    group_name=blocking_data.get("GroupName"),
                )
                blockings.append(blocking)
            except (ValueError, KeyError) as err:
                _LOGGER.warning("Failed to parse blocking: %s", err)
                continue

        return RentalSummary(
            year=year,
            creditor_id=creditor_id,
            property_id=lodging_id,
            reservations=reservations,
            blockings=blockings,
            allotments=response_data.get("Allotments", []),
        )

    def _get_auth_headers(self) -> Dict[str, str]:
        """Get authorization headers for API requests."""
        headers = {"Content-Type": "application/json"}

        if self._bearer_token:
            headers["Authorization"] = f"Bearer {self._bearer_token}"

        if self._x_auth_token:
            headers["X-Auth-Token"] = self._x_auth_token

        return headers

    @staticmethod
    def _parse_date(date_str: Optional[str]) -> Optional[datetime]:
        """Parse date string from API response.

        Args:
            date_str: Date string (expected format: YYYY-MM-DD)

        Returns:
            Parsed date object or None if parsing fails

        Raises:
            ValueError: If date string format is invalid
        """
        if not date_str:
            return None

        try:
            # Try parsing ISO date format (YYYY-MM-DD)
            return datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            _LOGGER.warning("Could not parse date: %s", date_str)
            raise
