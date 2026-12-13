"""Esmark integration for Home Assistant."""

import logging
from typing import Final

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import EsmarkAPI
from .coordinator import EsmarkDataUpdateCoordinator
from .const import DOMAIN, CONF_X_AUTH_TOKEN

_LOGGER = logging.getLogger(__name__)

PLATFORMS: Final = [Platform.CALENDAR, Platform.SENSOR, Platform.BINARY_SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Esmark integration from a config entry."""
    _LOGGER.debug("Setting up Esmark integration with entry: %s", entry.entry_id)

    hass.data.setdefault(DOMAIN, {})

    # Create API client
    session = async_get_clientsession(hass)
    api = EsmarkAPI(session, entry.data.get(CONF_X_AUTH_TOKEN))

    # Create coordinator
    coordinator = EsmarkDataUpdateCoordinator(
        hass=hass,
        api=api,
        email=entry.data[CONF_EMAIL],
        password=entry.data[CONF_PASSWORD],
        config_entry=entry,
    )

    # Perform initial refresh
    await coordinator.async_config_entry_first_refresh()

    hass.data[DOMAIN][entry.entry_id] = {
        "api": api,
        "coordinator": coordinator,
    }

    # Forward platform setup
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Setup reload listener
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload Esmark config entry."""
    _LOGGER.debug("Unloading Esmark integration: %s", entry.entry_id)

    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)

    return unload_ok


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload Esmark config entry."""
    await async_unload_entry(hass, entry)
    await async_setup_entry(hass, entry)
