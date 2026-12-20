"""Tests for authentication recovery and property verification."""

from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.esmark.api import EsmarkAuthenticationError
from custom_components.esmark.const import CONF_LODGING_IDS, DOMAIN
from custom_components.esmark.coordinator import EsmarkDataUpdateCoordinator
from custom_components.esmark.models import Session


@pytest.fixture
def entry(hass):
    """Create an existing Esmark account."""
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="esmark_456",
        data={CONF_EMAIL: "old@example.com", CONF_PASSWORD: "old", CONF_LODGING_IDS: [7421, 7422]},
    )
    config_entry.add_to_hass(hass)
    return config_entry


@pytest.fixture
def session_info():
    """Return a successful Esmark login."""
    return Session(
        user_id=123,
        email="new@example.com",
        token="token",
        creditor_id=456,
        lodging_ids=[7422, 7421],
    )


async def test_initial_login_rejected_starts_reauth(hass, entry):
    api = MagicMock()
    api._bearer_token = None
    api.login = AsyncMock(side_effect=EsmarkAuthenticationError())
    coordinator = EsmarkDataUpdateCoordinator(hass, api, "old@example.com", "old", entry)

    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


async def test_setup_auth_failure_creates_reauth_flow(hass, enable_custom_integrations, entry):
    with patch(
        "custom_components.esmark.api.EsmarkAPI.login",
        new=AsyncMock(side_effect=EsmarkAuthenticationError()),
    ):
        assert not await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert len(flows) == 1
    assert flows[0]["context"]["source"] == config_entries.SOURCE_REAUTH
    assert flows[0]["context"]["entry_id"] == entry.entry_id


async def test_periodic_auth_failure_creates_reauth_flow(
    hass, enable_custom_integrations, entry, session_info
):
    with (
        patch("custom_components.esmark.api.EsmarkAPI.login", new=AsyncMock(return_value=session_info)) as login,
        patch("custom_components.esmark.api.EsmarkAPI.has_calendar", new=AsyncMock(return_value={})),
        patch(
            "custom_components.esmark.api.EsmarkAPI.whoami",
            new=AsyncMock(side_effect=aiohttp.ClientResponseError(None, (), status=401)),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
        coordinator.api._bearer_token = "expired"
        login.side_effect = EsmarkAuthenticationError()
        await coordinator.async_refresh()
        await hass.async_block_till_done()

        flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
        assert len(flows) == 1
        assert flows[0]["context"]["source"] == config_entries.SOURCE_REAUTH
        assert flows[0]["context"]["entry_id"] == entry.entry_id

        login.side_effect = None
        with patch.object(hass.config_entries, "async_reload", wraps=hass.config_entries.async_reload) as reload_entry:
            result = await hass.config_entries.flow.async_configure(
                flows[0]["flow_id"], {CONF_EMAIL: "new@example.com", CONF_PASSWORD: "new"}
            )
            await hass.async_block_till_done()

        assert result["reason"] == "reauth_successful"
        reload_entry.assert_awaited_once_with(entry.entry_id)
        new_coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
        assert new_coordinator is not coordinator
        assert new_coordinator.email == "new@example.com"
        assert new_coordinator.password == "new"


async def test_initial_login_network_error_does_not_start_reauth(hass, entry):
    api = MagicMock()
    api._bearer_token = None
    api.login = AsyncMock(side_effect=aiohttp.ClientConnectionError())
    coordinator = EsmarkDataUpdateCoordinator(hass, api, "old@example.com", "old", entry)

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


async def test_expired_session_and_rejected_login(hass, entry):
    api = MagicMock()
    api._bearer_token = "expired"
    api.whoami = AsyncMock(side_effect=aiohttp.ClientResponseError(None, (), status=401))
    api.login = AsyncMock(side_effect=EsmarkAuthenticationError())
    coordinator = EsmarkDataUpdateCoordinator(hass, api, "old@example.com", "old", entry)

    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()
    api.login.assert_awaited_once()


async def test_session_network_error_does_not_retry_login(hass, entry):
    api = MagicMock()
    api._bearer_token = "token"
    api.whoami = AsyncMock(side_effect=aiohttp.ClientConnectionError())
    api.login = AsyncMock()
    coordinator = EsmarkDataUpdateCoordinator(hass, api, "old@example.com", "old", entry)

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    api.login.assert_not_awaited()


async def test_property_snapshot_updates(hass, entry, session_info):
    api = MagicMock()
    api._bearer_token = None
    api.login = AsyncMock(return_value=session_info)
    api.has_calendar = AsyncMock(return_value={})
    coordinator = EsmarkDataUpdateCoordinator(hass, api, "old@example.com", "old", entry)
    session_info.lodging_ids = [7421, 7423]

    await coordinator._async_update_data()

    assert entry.data[CONF_LODGING_IDS] == [7421, 7423]
    assert entry.data[CONF_PASSWORD] == "old"


async def start_reauth(hass, entry):
    return await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (EsmarkAuthenticationError(), "invalid_auth"),
        (aiohttp.ClientConnectionError(), "cannot_connect"),
    ],
)
async def test_initial_setup_form_errors(hass, enable_custom_integrations, failure, expected):
    with patch("custom_components.esmark.api.EsmarkAPI.login", new=AsyncMock(side_effect=failure)):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_EMAIL: "new@example.com", CONF_PASSWORD: "wrong"}
        )

    assert result["step_id"] == "user"
    assert result["errors"]["base"] == expected


async def test_reauth_updates_existing_entry(hass, enable_custom_integrations, entry, session_info):
    with patch("custom_components.esmark.api.EsmarkAPI.login", new=AsyncMock(return_value=session_info)):
        result = await start_reauth(hass, entry)
        assert result["step_id"] == "reauth_confirm"
        with patch.object(hass.config_entries, "async_schedule_reload") as reload_entry:
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"], {CONF_EMAIL: "new@example.com", CONF_PASSWORD: "new"}
            )

    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_EMAIL] == "new@example.com"
    assert entry.data[CONF_PASSWORD] == "new"
    assert set(entry.data[CONF_LODGING_IDS]) == {7421, 7422}
    reload_entry.assert_called_once_with(entry.entry_id)
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (EsmarkAuthenticationError(), "invalid_auth"),
        (aiohttp.ClientConnectionError(), "cannot_connect"),
        ("account", "wrong_account"),
        ("properties", "properties_changed"),
        ("added", "properties_changed"),
        ("removed", "properties_changed"),
    ],
)
async def test_reauth_errors_allow_retry(
    hass, enable_custom_integrations, entry, session_info, failure, expected
):
    if failure == "account":
        session_info.creditor_id = 999
    elif failure == "properties":
        session_info.lodging_ids = [7421, 9999]
    elif failure == "added":
        session_info.lodging_ids = [7421, 7422, 9999]
    elif failure == "removed":
        session_info.lodging_ids = [7421]
    login = AsyncMock(return_value=session_info)
    if isinstance(failure, Exception):
        login.side_effect = failure

    with patch("custom_components.esmark.api.EsmarkAPI.login", new=login):
        result = await start_reauth(hass, entry)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_EMAIL: "new@example.com", CONF_PASSWORD: "new"}
        )

    assert result["step_id"] == "reauth_confirm"
    assert result["errors"]["base"] == expected
    assert entry.data[CONF_EMAIL] == "old@example.com"
    assert entry.data[CONF_PASSWORD] == "old"
    assert entry.data[CONF_LODGING_IDS] == [7421, 7422]


async def test_reauth_retry_after_invalid_credentials(
    hass, enable_custom_integrations, entry, session_info
):
    login = AsyncMock(side_effect=[EsmarkAuthenticationError(), session_info])
    with patch("custom_components.esmark.api.EsmarkAPI.login", new=login):
        result = await start_reauth(hass, entry)
        flow_id = result["flow_id"]
        result = await hass.config_entries.flow.async_configure(
            flow_id, {CONF_EMAIL: "new@example.com", CONF_PASSWORD: "wrong"}
        )
        assert result["errors"]["base"] == "invalid_auth"
        with patch.object(hass.config_entries, "async_schedule_reload") as reload_entry:
            result = await hass.config_entries.flow.async_configure(
                flow_id, {CONF_EMAIL: "new@example.com", CONF_PASSWORD: "correct"}
            )

    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_PASSWORD] == "correct"
    reload_entry.assert_called_once_with(entry.entry_id)


@pytest.mark.parametrize("registered", [True, False])
async def test_legacy_property_registry(hass, enable_custom_integrations, entry, session_info, registered):
    hass.config_entries.async_update_entry(
        entry, data={CONF_EMAIL: "old@example.com", CONF_PASSWORD: "old"}
    )
    if registered:
        registry = dr.async_get(hass)
        for lodging_id in (7421, 7422):
            registry.async_get_or_create(
                config_entry_id=entry.entry_id, identifiers={(DOMAIN, f"esmark_{lodging_id}")}
            )

    with patch("custom_components.esmark.api.EsmarkAPI.login", new=AsyncMock(return_value=session_info)):
        result = await start_reauth(hass, entry)
        with patch.object(hass.config_entries, "async_schedule_reload"):
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"], {CONF_EMAIL: "new@example.com", CONF_PASSWORD: "new"}
            )

    if registered:
        assert result["reason"] == "reauth_successful"
        assert set(entry.data[CONF_LODGING_IDS]) == {7421, 7422}
    else:
        assert result["errors"]["base"] == "properties_unknown"
        assert entry.data[CONF_PASSWORD] == "old"