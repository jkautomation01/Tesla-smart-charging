"""Config flow for the Lease Mileage Tracker integration."""

from __future__ import annotations

from datetime import date
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from .const import (
    CONF_COST_PER_KM_OVER,
    CONF_END_DATE,
    CONF_ODOMETER_ENTITY,
    CONF_START_DATE,
    CONF_START_ODOMETER_KM,
    CONF_TOTAL_ALLOWED_KM,
    DEFAULT_COST_PER_KM_OVER,
    DEFAULT_START_ODOMETER_KM,
    DEFAULT_TOTAL_ALLOWED_KM,
    DOMAIN,
)

CONF_NAME = "name"


def _build_schema(defaults: dict[str, Any], include_name: bool = True) -> vol.Schema:
    fields: dict[Any, Any] = {}

    if include_name:
        fields[vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, "Model Y Lease"))] = str

    odometer_default = defaults.get(CONF_ODOMETER_ENTITY)
    fields[
        vol.Required(CONF_ODOMETER_ENTITY, default=odometer_default)
        if odometer_default is not None
        else vol.Required(CONF_ODOMETER_ENTITY)
    ] = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))

    start_default = defaults.get(CONF_START_DATE)
    fields[
        vol.Required(CONF_START_DATE, default=start_default)
        if start_default is not None
        else vol.Required(CONF_START_DATE)
    ] = selector.DateSelector()

    end_default = defaults.get(CONF_END_DATE)
    fields[
        vol.Required(CONF_END_DATE, default=end_default)
        if end_default is not None
        else vol.Required(CONF_END_DATE)
    ] = selector.DateSelector()

    fields[
        vol.Required(
            CONF_START_ODOMETER_KM,
            default=defaults.get(CONF_START_ODOMETER_KM, DEFAULT_START_ODOMETER_KM),
        )
    ] = selector.NumberSelector(
        selector.NumberSelectorConfig(
            mode=selector.NumberSelectorMode.BOX, min=0, step=0.1, unit_of_measurement="km"
        )
    )

    fields[
        vol.Required(
            CONF_TOTAL_ALLOWED_KM,
            default=defaults.get(CONF_TOTAL_ALLOWED_KM, DEFAULT_TOTAL_ALLOWED_KM),
        )
    ] = selector.NumberSelector(
        selector.NumberSelectorConfig(
            mode=selector.NumberSelectorMode.BOX, min=0, step=1, unit_of_measurement="km"
        )
    )

    fields[
        vol.Optional(
            CONF_COST_PER_KM_OVER,
            default=defaults.get(CONF_COST_PER_KM_OVER, DEFAULT_COST_PER_KM_OVER),
        )
    ] = selector.NumberSelector(
        selector.NumberSelectorConfig(
            mode=selector.NumberSelectorMode.BOX, min=0, step=0.01, unit_of_measurement="EUR"
        )
    )

    return vol.Schema(fields)


def _validate(hass: HomeAssistant, data: dict[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}

    try:
        start = date.fromisoformat(str(data[CONF_START_DATE]))
        end = date.fromisoformat(str(data[CONF_END_DATE]))
        if end <= start:
            errors["base"] = "end_before_start"
    except ValueError:
        errors["base"] = "invalid_date"

    if data.get(CONF_TOTAL_ALLOWED_KM, 0) <= 0:
        errors[CONF_TOTAL_ALLOWED_KM] = "must_be_positive"

    if hass.states.get(data[CONF_ODOMETER_ENTITY]) is None:
        errors[CONF_ODOMETER_ENTITY] = "entity_not_found"

    return errors


class LeaseMileageConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle initial setup of a lease mileage tracker."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = _validate(self.hass, user_input)
            if not errors:
                await self.async_set_unique_id(user_input[CONF_ODOMETER_ENTITY])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=user_input[CONF_NAME], data=user_input)

        return self.async_show_form(
            step_id="user",
            data_schema=_build_schema(user_input or {}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> LeaseMileageOptionsFlow:
        return LeaseMileageOptionsFlow()


class LeaseMileageOptionsFlow(OptionsFlow):
    """Allow editing lease terms after setup, without recreating the integration."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        current = {**self.config_entry.data, **self.config_entry.options}

        if user_input is not None:
            merged = {**current, **user_input}
            errors = _validate(self.hass, merged)
            if not errors:
                return self.async_create_entry(data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=_build_schema(user_input or current, include_name=False),
            errors=errors,
        )
