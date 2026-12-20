"""API client for Esmark integration."""

import logging
import re
from typing import Optional, Dict, Any
from datetime import date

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


class EsmarkAuthenticationError(Exception):
    """The supplied Esmark credentials were rejected."""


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
        self._auth_x_auth_token: Optional[str] = None  # For auth.svc.esmark.dk
        self._login_owner_x_auth_token: Optional[str] = None  # For login-owner.svc.esmark.dk

    async def _get_x_auth_tokens(self) -> tuple[str, str]:
        """Fetch both X-AUTH-TOKEN values from Esmark login page.

        The tokens are embedded in window.__NUXT__.config:
        - auth.key: for auth.svc.esmark.dk endpoints (login)
        - loginOwner.publicKey: for login-owner.svc.esmark.dk endpoints

        Returns:
            Tuple of (auth_token, login_owner_token)

        Raises:
            ValueError: Unable to extract tokens from page
            aiohttp.ClientError: Network error
        """
        if self._auth_x_auth_token and self._login_owner_x_auth_token:
            return self._auth_x_auth_token, self._login_owner_x_auth_token

        try:
            async with self._session.get(
                LOGIN_PAGE_URL,
                timeout=aiohttp.ClientTimeout(total=API_REQUEST_TIMEOUT),
            ) as resp:
                resp.raise_for_status()
                html = await resp.text()

                # Extract auth.key: auth:{host:"...",key:"..."}
                auth_match = re.search(r'auth:\{host:"[^"]+",key:"([^"]+)"\}', html)
                if not auth_match:
                    raise ValueError("Could not find auth.key in login page configuration")
                self._auth_x_auth_token = auth_match.group(1)

                # Extract loginOwner.publicKey: loginOwner:{host:"...",publicKey:"..."}
                owner_match = re.search(r'loginOwner:\{host:"[^"]+",publicKey:"([^"]+)"\}', html)
                if not owner_match:
                    raise ValueError("Could not find loginOwner.publicKey in login page configuration")
                self._login_owner_x_auth_token = owner_match.group(1)

                _LOGGER.debug("Successfully extracted both X-AUTH-TOKEN values from login page")
                return self._auth_x_auth_token, self._login_owner_x_auth_token

        except aiohttp.ClientError as err:
            _LOGGER.error("Failed to fetch login page for X-AUTH-TOKEN values: %s", err)
            raise

    async def _get_x_auth_token(self) -> str:
        """Fetch X-AUTH-TOKEN from Esmark login page (for auth.svc.esmark.dk).

        Returns:
            X-AUTH-TOKEN value for auth endpoint

        Raises:
            ValueError: Unable to extract token from page
            aiohttp.ClientError: Network error
        """
        auth_token, _ = await self._get_x_auth_tokens()
        return auth_token

    async def login(self, email: str, password: str) -> Session:
        """Login to Esmark and obtain authentication tokens.

        Args:
            email: User email/username
            password: User password

        Returns:
            Session object with authentication details

        Raises:
            aiohttp.ClientError: Network or HTTP errors
            EsmarkAuthenticationError: Invalid credentials
            ValueError: Invalid response format
        """
        url = f"{AUTH_API_URL}/login/owner/"
        
        # Fetch both X-AUTH-TOKEN values from login page and cache them
        self._auth_x_auth_token, self._login_owner_x_auth_token = await self._get_x_auth_tokens()
        
        headers = {
            "Content-Type": "application/json",
            "X-AUTH-TOKEN": self._auth_x_auth_token,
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
                if resp.status == 401:
                    raise EsmarkAuthenticationError("Invalid username or password")
                data = await resp.json()

                # Check for API error response
                if data.get("data", {}).get("error") == "Unauthorized":
                    _LOGGER.debug("Login failed - Invalid credentials")
                    raise EsmarkAuthenticationError("Invalid username or password")

                resp.raise_for_status()

        except aiohttp.ClientError as err:
            _LOGGER.error("API login error: %s", err)
            raise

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
        headers = self._get_auth_headers(url)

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
        headers = self._get_auth_headers(url)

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
        headers = self._get_auth_headers(url)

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
        headers = self._get_auth_headers(url)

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
                    id=str(res_data.get("ReservationId", "")),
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
                    start_date=self._parse_date(blocking_data.get("BlockedFrom")),
                    end_date=self._parse_date(blocking_data.get("BlockedTo")),
                    group_name=blocking_data.get("BlockingGroup"),
                    note=blocking_data.get("Note"),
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

    def _get_auth_headers(self, url: Optional[str] = None) -> Dict[str, str]:
        """Get authorization headers for API requests.
        
        Args:
            url: Optional URL to determine which X-AUTH-TOKEN to use
        """
        headers = {"Content-Type": "application/json"}

        if self._bearer_token:
            headers["Authorization"] = f"Bearer {self._bearer_token}"

        # Choose correct X-AUTH-TOKEN based on endpoint URL
        if url and "login-owner.svc" in url:
            # Use login_owner token for login-owner.svc.esmark.dk endpoints
            if self._login_owner_x_auth_token:
                headers["X-Auth-Token"] = self._login_owner_x_auth_token
        else:
            # Use auth token for auth.svc.esmark.dk endpoints (default)
            if self._auth_x_auth_token:
                headers["X-Auth-Token"] = self._auth_x_auth_token

        return headers


    @staticmethod
    def _parse_date(date_str: Optional[str]) -> Optional[date]:
        """Parse date string from API response.

        Args:
            date_str: Date string (YYYY-MM-DD or ISO 8601 datetime format)

        Returns:
            Parsed date object or None if parsing fails

        Raises:
            ValueError: If date string format is invalid
        """
        if not date_str:
            return None

        try:
            # Supports both YYYY-MM-DD and ISO 8601 datetime strings
            # Example: 2027-08-27T00:00:00.000
            return date.fromisoformat(date_str[:10])
        except (ValueError, TypeError):
            _LOGGER.warning("Could not parse date: %s", date_str)
            raise
