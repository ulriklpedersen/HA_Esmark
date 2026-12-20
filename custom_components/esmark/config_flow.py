"""Config flow for Esmark integration."""

import logging
from typing import Any, Dict, Optional

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers import device_registry as dr
from homeassistant.exceptions import HomeAssistantError

from .api import EsmarkAPI, EsmarkAuthenticationError
from .const import CONF_LODGING_IDS, DOMAIN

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
            }
        )

        return self.async_show_form(step_id="user", data_schema=data_schema)

    async def async_step_reauth(self, entry_data: Dict[str, Any]) -> FlowResult:
        """Start reauthentication for an existing entry."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: Optional[Dict[str, Any]] = None
    ) -> FlowResult:
        """Validate new credentials and update the existing entry."""
        config_entry = self._get_reauth_entry()
        errors = {}
        if user_input is not None:
            try:
                session_info = await self._async_validate_credentials(self.hass, user_input)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            else:
                expected_ids = config_entry.data.get(CONF_LODGING_IDS)
                if expected_ids is None:
                    registry = dr.async_get(self.hass)
                    expected_ids = [
                        identifier.removeprefix("esmark_")
                        for device in dr.async_entries_for_config_entry(registry, config_entry.entry_id)
                        for domain, identifier in device.identifiers
                        if domain == DOMAIN and identifier.startswith("esmark_")
                    ]
                if config_entry.unique_id != f"esmark_{session_info['creditor_id']}":
                    errors["base"] = "wrong_account"
                elif not expected_ids:
                    errors["base"] = "properties_unknown"
                elif {str(value) for value in expected_ids} != {
                    str(value) for value in session_info["lodging_ids"]
                }:
                    errors["base"] = "properties_changed"
                else:
                    return self.async_update_reload_and_abort(
                        config_entry,
                        data_updates={
                            CONF_EMAIL: user_input[CONF_EMAIL],
                            CONF_PASSWORD: user_input[CONF_PASSWORD],
                            CONF_LODGING_IDS: session_info["lodging_ids"],
                        },
                    )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_EMAIL,
                        default=(user_input or {}).get(
                            CONF_EMAIL, config_entry.data.get(CONF_EMAIL, "")
                        ),
                    ): str,
                    vol.Required(CONF_PASSWORD): str,
                }
            ),
            errors=errors,
        )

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
                    }
                ),
                errors={"base": "cannot_connect"},
                description_placeholders={"error_details": str(err)},
            )
        except InvalidAuth as err:
            _LOGGER.error("Invalid credentials: %s", err)
            return self.async_show_form(
                step_id="user",
                data_schema=vol.Schema(
                    {
                        vol.Required(CONF_EMAIL): str,
                        vol.Required(CONF_PASSWORD): str,
                    }
                ),
                errors={"base": "invalid_auth"},
                description_placeholders={"error_details": str(err)},
            )

        await self.async_set_unique_id(f"esmark_{session_info['creditor_id']}")
        self._abort_if_unique_id_configured()

        return self.async_create_entry(
            title=f"Esmark ({session_info['email']})",
            data={
                CONF_EMAIL: user_input[CONF_EMAIL],
                CONF_PASSWORD: user_input[CONF_PASSWORD],
                CONF_LODGING_IDS: session_info["lodging_ids"],
            },
        )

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
        api = EsmarkAPI(session)

        try:
            session_info = await api.login(
                user_input[CONF_EMAIL],
                user_input[CONF_PASSWORD],
            )
        except EsmarkAuthenticationError as err:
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
