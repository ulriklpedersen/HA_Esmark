"""Config flow for Esmark integration."""

import logging
from typing import Any, Dict, Optional

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.exceptions import HomeAssistantError

from .api import EsmarkAPI
from .const import DOMAIN, CONF_X_AUTH_TOKEN

_LOGGER = logging.getLogger(__name__)


class EsmarkConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow for Esmark integration."""

    VERSION = 1

    async def async_step_user(
        self, user_input: Optional[Dict[str, Any]] = None
    ) -> FlowResult:
        """Handle user-initiated config flow."""
        if user_input is not None:
            return await self._async_validate_and_create(user_input)

        data_schema = vol.Schema(
            {
                vol.Required(CONF_EMAIL): str,
                vol.Required(CONF_PASSWORD): str,
                vol.Optional(CONF_X_AUTH_TOKEN, default=""): str,
            }
        )

        return self.async_show_form(step_id="user", data_schema=data_schema)

    async def async_step_reauth(self, user_input: Optional[Dict[str, Any]] = None) -> FlowResult:
        """Handle reauthentication."""
        config_entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])

        if user_input is not None:
            return await self._async_validate_and_update(config_entry, user_input)

        data_schema = vol.Schema(
            {
                vol.Required(CONF_EMAIL, default=config_entry.data.get(CONF_EMAIL, "")): str,
                vol.Required(CONF_PASSWORD): str,
                vol.Optional(CONF_X_AUTH_TOKEN, default=config_entry.data.get(CONF_X_AUTH_TOKEN, "")): str,
            }
        )

        return self.async_show_form(step_id="reauth", data_schema=data_schema)

    async def _async_validate_and_create(self, user_input: Dict[str, Any]) -> FlowResult:
        """Validate credentials and create config entry."""
        try:
            session_info = await self._async_validate_credentials(
                self.hass, user_input
            )
        except CannotConnect as err:
            _LOGGER.error("Cannot connect to Esmark: %s", err)
            return self.async_show_form(
                step_id="user",
                data_schema=vol.Schema(
                    {
                        vol.Required(CONF_EMAIL): str,
                        vol.Required(CONF_PASSWORD): str,
                        vol.Optional(CONF_X_AUTH_TOKEN, default=""): str,
                    }
                ),
                errors={"base": "cannot_connect"},
            )
        except InvalidAuth as err:
            _LOGGER.error("Invalid credentials: %s", err)
            return self.async_show_form(
                step_id="user",
                data_schema=vol.Schema(
                    {
                        vol.Required(CONF_EMAIL): str,
                        vol.Required(CONF_PASSWORD): str,
                        vol.Optional(CONF_X_AUTH_TOKEN, default=""): str,
                    }
                ),
                errors={"base": "invalid_auth"},
            )

        await self.async_set_unique_id(f"esmark_{session_info['creditor_id']}")
        self._abort_if_unique_id_configured()

        return self.async_create_entry(
            title=f"Esmark ({session_info['email']})",
            data={
                CONF_EMAIL: user_input[CONF_EMAIL],
                CONF_PASSWORD: user_input[CONF_PASSWORD],
                CONF_X_AUTH_TOKEN: user_input.get(CONF_X_AUTH_TOKEN, ""),
            },
        )

    async def _async_validate_and_update(
        self, config_entry: config_entries.ConfigEntry, user_input: Dict[str, Any]
    ) -> FlowResult:
        """Validate credentials and update config entry."""
        try:
            await self._async_validate_credentials(self.hass, user_input)
        except (CannotConnect, InvalidAuth) as err:
            _LOGGER.error("Validation failed during reauth: %s", err)
            return self.async_abort(reason="reauth_failed")

        self.hass.config_entries.async_update_entry(
            config_entry,
            data={
                CONF_EMAIL: user_input[CONF_EMAIL],
                CONF_PASSWORD: user_input[CONF_PASSWORD],
                CONF_X_AUTH_TOKEN: user_input.get(CONF_X_AUTH_TOKEN, ""),
            },
        )

        await self.hass.config_entries.async_reload(config_entry.entry_id)
        return self.async_abort(reason="reauth_successful")

    @staticmethod
    async def _async_validate_credentials(
        hass: HomeAssistant, user_input: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Validate Esmark credentials.

        Args:
            hass: Home Assistant instance
            user_input: User input dictionary

        Returns:
            Session information

        Raises:
            CannotConnect: Network error
            InvalidAuth: Authentication failed
        """
        session = async_get_clientsession(hass)
        api = EsmarkAPI(session, user_input.get(CONF_X_AUTH_TOKEN))

        try:
            session_info = await api.login(
                user_input[CONF_EMAIL],
                user_input[CONF_PASSWORD],
            )
        except ValueError as err:
            raise InvalidAuth(str(err)) from err
        except Exception as err:
            raise CannotConnect(str(err)) from err

        # Validate we have at least one property
        if not session_info.lodging_ids:
            raise CannotConnect("No properties found for this account")

        return {
            "creditor_id": session_info.creditor_id,
            "email": session_info.email,
            "lodging_ids": session_info.lodging_ids,
        }


class CannotConnect(HomeAssistantError):
    """Error to indicate we cannot connect."""


class InvalidAuth(HomeAssistantError):
    """Error to indicate invalid authentication."""
