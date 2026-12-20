"""Tests for Esmark API client."""

import pytest
from unittest.mock import AsyncMock, MagicMock
from datetime import datetime
import aiohttp

from custom_components.esmark.api import EsmarkAPI, EsmarkAuthenticationError
from custom_components.esmark.models import Reservation, Blocking


@pytest.fixture
def mock_session():
    """Create a mock aiohttp session."""
    return MagicMock(spec=aiohttp.ClientSession)


@pytest.fixture
def api_client(mock_session):
    """Create an API client with mock session."""
    client = EsmarkAPI(mock_session)
    client._auth_x_auth_token = "test_token"
    client._login_owner_x_auth_token = "test_owner_token"
    return client


class TestLogin:
    """Tests for login functionality."""

    async def test_login_success(self, api_client, mock_session):
        """Test successful login."""
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(
            return_value={
                "data": {
                    "id": 123,
                    "email": "test@example.com",
                    "token": "bearer_token_123",
                    "specifier": 456,
                    "details": {"lodgings": [7421, 7422]},
                    "permissions": [],
                }
            }
        )
        mock_session.post.return_value.__aenter__.return_value = mock_response

        session_info = await api_client.login("test@example.com", "password123")

        assert session_info.email == "test@example.com"
        assert session_info.token == "bearer_token_123"
        assert session_info.creditor_id == 456
        assert session_info.lodging_ids == [7421, 7422]

    async def test_login_invalid_credentials(self, api_client, mock_session):
        """Test login with invalid credentials."""
        mock_response = MagicMock()
        mock_response.status = 401
        mock_session.post.return_value.__aenter__.return_value = mock_response

        with pytest.raises(EsmarkAuthenticationError):
            await api_client.login("test@example.com", "wrong_password")
        mock_response.json.assert_not_called()

    async def test_login_network_error(self, api_client, mock_session):
        """Test login with network error."""
        mock_session.post.return_value.__aenter__.side_effect = aiohttp.ClientError()

        with pytest.raises(aiohttp.ClientError):
            await api_client.login("test@example.com", "password123")

    async def test_unauthorized_body(self, api_client, mock_session):
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(return_value={"data": {"error": "Unauthorized"}})
        mock_session.post.return_value.__aenter__.return_value = mock_response

        with pytest.raises(EsmarkAuthenticationError):
            await api_client.login("test@example.com", "wrong_password")

    async def test_login_page_network_error(self, api_client, mock_session):
        api_client._auth_x_auth_token = None
        mock_session.get.return_value.__aenter__.side_effect = aiohttp.ClientConnectionError()

        with pytest.raises(aiohttp.ClientConnectionError):
            await api_client.login("test@example.com", "password123")


class TestWhoami:
    """Tests for whoami endpoint."""

    async def test_whoami_success(self, api_client, mock_session):
        """Test successful whoami call."""
        api_client._bearer_token = "test_bearer_token"
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(
            return_value={"data": {"id": 123, "email": "test@example.com"}}
        )
        mock_session.post.return_value.__aenter__.return_value = mock_response

        result = await api_client.whoami()

        assert result["id"] == 123
        assert result["email"] == "test@example.com"


class TestRentalSummary:
    """Tests for rental summary parsing."""

    async def test_rental_summary_parsing(self, api_client, mock_session):
        """Test parsing rental summary data."""
        api_client._bearer_token = "test_bearer_token"
        api_client._creditor_id = 456

        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(
            return_value={
                "data": {
                    "Year": 2027,
                    "CreditorId": 456,
                    "Reservations": [
                        {
                            "Id": "res_1",
                            "ArrivalDate": "2027-01-15",
                            "DepartureDate": "2027-01-20",
                            "ReservationStatus": 4,
                            "ReservationType": "Booking",
                            "HasLiveBookings": True,
                            "HasBookings": True,
                        }
                    ],
                    "Blockings": [
                        {
                            "Id": "block_1",
                            "BlockedFrom": "2027-02-01",
                            "BlockedTo": "2027-02-05",
                            "BlockingGroup": "Ejerspærring",
                        }
                    ],
                    "Allotments": [],
                }
            }
        )
        mock_session.get.return_value.__aenter__.return_value = mock_response

        summary = await api_client.rental_summary(7421, 2027)

        assert summary.year == 2027
        assert len(summary.reservations) == 1
        assert summary.reservations[0].status == 4
        assert summary.reservations[0].is_confirmed is True
        assert len(summary.blockings) == 1
        assert summary.blockings[0].is_owner_blocking is True

    async def test_rental_summary_with_quote_status(self, api_client, mock_session):
        """Test parsing reservation with Quote status."""
        api_client._bearer_token = "test_bearer_token"
        api_client._creditor_id = 456

        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(
            return_value={
                "data": {
                    "Year": 2027,
                    "CreditorId": 456,
                    "Reservations": [
                        {
                            "Id": "res_2",
                            "ArrivalDate": "2027-03-01",
                            "DepartureDate": "2027-03-05",
                            "ReservationStatus": 3,
                            "ReservationType": "Quote",
                            "HasLiveBookings": False,
                            "HasBookings": False,
                        }
                    ],
                    "Blockings": [],
                    "Allotments": [],
                }
            }
        )
        mock_session.get.return_value.__aenter__.return_value = mock_response

        summary = await api_client.rental_summary(7421, 2027)

        # Status 3 (Quote) should not be confirmed
        assert summary.reservations[0].status == 3
        assert summary.reservations[0].is_confirmed is False


class TestDateParsing:
    """Tests for date parsing."""

    def test_parse_valid_date(self, api_client):
        """Test parsing valid ISO date."""
        result = api_client._parse_date("2027-01-15")
        assert result.year == 2027
        assert result.month == 1
        assert result.day == 15

    def test_parse_invalid_date(self, api_client):
        """Test parsing invalid date format."""
        with pytest.raises(ValueError):
            api_client._parse_date("15/01/2027")

    def test_parse_none_date(self, api_client):
        """Test parsing None date."""
        result = api_client._parse_date(None)
        assert result is None

    def test_parse_empty_string(self, api_client):
        """Test parsing empty string."""
        result = api_client._parse_date("")
        assert result is None
