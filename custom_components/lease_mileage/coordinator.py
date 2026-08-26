"""Data update coordinator for the Lease Mileage Tracker integration."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, STATE_UNAVAILABLE, STATE_UNKNOWN, UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import DistanceConverter

from .const import (
    CONF_COST_PER_KM_OVER,
    CONF_END_DATE,
    CONF_ODOMETER_ENTITY,
    CONF_START_DATE,
    CONF_START_ODOMETER_KM,
    CONF_TOTAL_ALLOWED_KM,
    DEFAULT_COST_PER_KM_OVER,
    DOMAIN,
    UPDATE_INTERVAL_MINUTES,
)

_LOGGER = logging.getLogger(__name__)


class LeaseMileageCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Computes lease mileage budget metrics from a source odometer sensor."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(minutes=UPDATE_INTERVAL_MINUTES),
        )
        self.entry = entry
        self._apply_config(entry)

    def _apply_config(self, entry: ConfigEntry) -> None:
        conf = {**entry.data, **entry.options}
        self.odometer_entity_id: str = conf[CONF_ODOMETER_ENTITY]
        self.start_date: date = date.fromisoformat(conf[CONF_START_DATE])
        self.end_date: date = date.fromisoformat(conf[CONF_END_DATE])
        self.start_odometer_km: float = float(conf[CONF_START_ODOMETER_KM])
        self.total_allowed_km: float = float(conf[CONF_TOTAL_ALLOWED_KM])
        self.cost_per_km_over: float = float(
            conf.get(CONF_COST_PER_KM_OVER, DEFAULT_COST_PER_KM_OVER) or 0.0
        )

    async def _async_update_data(self) -> dict[str, Any]:
        state = self.hass.states.get(self.odometer_entity_id)
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, ""):
            raise UpdateFailed(f"Odometer entity {self.odometer_entity_id} is unavailable")

        try:
            raw_value = float(state.state)
        except ValueError as err:
            raise UpdateFailed(
                f"Odometer entity {self.odometer_entity_id} has a non-numeric state: {state.state}"
            ) from err

        source_unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
        if source_unit and source_unit != UnitOfLength.KILOMETERS:
            try:
                current_km = DistanceConverter.convert(
                    raw_value, source_unit, UnitOfLength.KILOMETERS
                )
            except Exception:  # noqa: BLE001 - unrecognized unit, assume already km
                _LOGGER.warning(
                    "Could not convert %s from unit '%s' to km; treating raw value as kilometers",
                    self.odometer_entity_id,
                    source_unit,
                )
                current_km = raw_value
        else:
            current_km = raw_value

        today = dt_util.now().date()

        total_term_days = max((self.end_date - self.start_date).days, 1)
        days_elapsed = max(min((today - self.start_date).days, total_term_days), 0)
        days_remaining = max((self.end_date - today).days, 0)

        km_driven = current_km - self.start_odometer_km
        km_remaining = self.total_allowed_km - km_driven

        pace_km_per_day = km_driven / days_elapsed if days_elapsed > 0 else 0.0
        allowed_km_per_day_remaining = (
            km_remaining / days_remaining if days_remaining > 0 else 0.0
        )

        projected_total_km = pace_km_per_day * total_term_days
        projected_over_under_km = projected_total_km - self.total_allowed_km

        usage_percent = (
            (km_driven / self.total_allowed_km * 100) if self.total_allowed_km else 0.0
        )

        projected_extra_cost = max(projected_over_under_km, 0.0) * self.cost_per_km_over

        return {
            "km_driven": round(km_driven, 1),
            "km_remaining": round(km_remaining, 1),
            "days_remaining": days_remaining,
            "days_elapsed": days_elapsed,
            "total_term_days": total_term_days,
            "pace_km_per_day": round(pace_km_per_day, 2),
            "allowed_km_per_day_remaining": round(allowed_km_per_day_remaining, 2),
            "projected_total_km": round(projected_total_km, 1),
            "projected_over_under_km": round(projected_over_under_km, 1),
            "usage_percent": round(usage_percent, 1),
            "projected_extra_cost": round(projected_extra_cost, 2),
            "over_budget_pace": projected_over_under_km > 0,
        }
