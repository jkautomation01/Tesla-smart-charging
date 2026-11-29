"""Data update coordinator for the Lease Mileage Tracker integration."""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, STATE_UNAVAILABLE, STATE_UNKNOWN, UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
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
    HISTORY_STORAGE_VERSION,
    RECENT_PACE_WINDOW_DAYS,
    TREND_WEIGHT_MAX,
    TREND_WEIGHT_RAMP_MONTHS,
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
        self._store: Store = Store(
            hass, HISTORY_STORAGE_VERSION, f"{DOMAIN}_{entry.entry_id}_history"
        )
        self._history: list[tuple[datetime, float]] = []
        self._history_loaded = False

        # Monthly driving trend, read from the odometer sensor's own long-term recorder
        # statistics. Refreshed at most once a day since it only changes slowly.
        self._trend_last_computed: date | None = None
        self._trend_months: list[dict[str, Any]] = []
        self._trend_pace_km_per_day: float | None = None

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

    async def _async_load_history(self) -> None:
        """Load persisted odometer samples once, so the rolling pace survives restarts/reloads."""
        if self._history_loaded:
            return
        self._history_loaded = True
        stored = await self._store.async_load()
        if not stored:
            return
        for timestamp_str, km in stored:
            parsed = dt_util.parse_datetime(timestamp_str)
            if parsed is not None:
                self._history.append((parsed, float(km)))

    async def _async_record_sample(self, now: datetime, current_km: float) -> tuple[float, float]:
        """Record the latest odometer sample and return (recent_km_driven, recent_span_days)."""
        self._history.append((now, current_km))

        cutoff = now - timedelta(days=RECENT_PACE_WINDOW_DAYS)
        pruned: list[tuple[datetime, float]] = []
        anchor: tuple[datetime, float] | None = None
        for timestamp, km in self._history:
            if timestamp < cutoff:
                anchor = (timestamp, km)
            else:
                pruned.append((timestamp, km))
        if anchor is not None:
            pruned.insert(0, anchor)
        self._history = pruned

        await self._store.async_save(
            [[timestamp.isoformat(), km] for timestamp, km in self._history]
        )

        oldest_timestamp, oldest_km = self._history[0]
        span_days = min(
            (now - oldest_timestamp).total_seconds() / 86400, RECENT_PACE_WINDOW_DAYS
        )
        return current_km - oldest_km, span_days

    async def _async_update_trend(self, now: datetime) -> None:
        """Refresh the monthly driving trend from the recorder's long-term statistics.

        This only changes once a month, so it's queried at most once a day rather
        than on every coordinator update.
        """
        today = now.date()
        if self._trend_last_computed == today:
            return
        self._trend_last_computed = today

        try:
            recorder_instance = get_instance(self.hass)
        except (KeyError, RuntimeError) as err:
            _LOGGER.warning("Recorder is not available for mileage trend data: %s", err)
            return

        try:
            stats = await recorder_instance.async_add_executor_job(
                statistics_during_period,
                self.hass,
                dt_util.utc_from_timestamp(0),
                now,
                {self.odometer_entity_id},
                "month",
                None,
                {"change"},
            )
        except Exception as err:  # noqa: BLE001 - recorder may be busy/migrating
            _LOGGER.warning(
                "Could not read recorder statistics for %s: %s", self.odometer_entity_id, err
            )
            return

        rows = stats.get(self.odometer_entity_id, [])
        try:
            months: list[dict[str, Any]] = []
            total_change = 0.0
            for row in rows:
                change = row.get("change")
                if change is None:
                    continue
                bucket_start = dt_util.utc_from_timestamp(row["start"])
                months.append(
                    {"month": bucket_start.strftime("%Y-%m"), "km_driven": round(change, 1)}
                )
                total_change += change

            if not months:
                self._trend_months = []
                self._trend_pace_km_per_day = None
                return

            earliest_start = dt_util.utc_from_timestamp(rows[0]["start"])
            span_days = max((now - earliest_start).total_seconds() / 86400, 1)
        except Exception as err:  # noqa: BLE001 - don't let an unexpected row shape break setup
            _LOGGER.warning(
                "Could not process recorder statistics for %s: %s", self.odometer_entity_id, err
            )
            return

        self._trend_months = months
        self._trend_pace_km_per_day = round(total_change / span_days, 2)

    async def _async_update_data(self) -> dict[str, Any]:
        await self._async_load_history()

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
        now = dt_util.utcnow()

        total_term_days = max((self.end_date - self.start_date).days, 1)
        days_elapsed = max(min((today - self.start_date).days, total_term_days), 0)
        days_remaining = max((self.end_date - today).days, 0)

        km_driven = current_km - self.start_odometer_km
        km_remaining = self.total_allowed_km - km_driven

        pace_km_per_day = km_driven / days_elapsed if days_elapsed > 0 else 0.0
        allowed_km_per_day_remaining = (
            km_remaining / days_remaining if days_remaining > 0 else 0.0
        )

        recent_km_driven, recent_span_days = await self._async_record_sample(now, current_km)
        recent_pace_km_per_day = (
            recent_km_driven / recent_span_days if recent_span_days >= 1 else pace_km_per_day
        )

        await self._async_update_trend(now)

        # Blend in the long-horizon recorder trend, with its weight ramping up as more
        # months of trend history accumulate (capped so it never outweighs the more
        # responsive recent pace -- see const.py). With no trend data yet, this is just
        # the recent pace, unchanged from before.
        trend_weight = 0.0
        blended_pace_km_per_day = recent_pace_km_per_day
        if self._trend_pace_km_per_day is not None:
            trend_weight = min(len(self._trend_months) / TREND_WEIGHT_RAMP_MONTHS, TREND_WEIGHT_MAX)
            blended_pace_km_per_day = (
                (1 - trend_weight) * recent_pace_km_per_day
                + trend_weight * self._trend_pace_km_per_day
            )

        # Project from what's actually been driven so far, forecasting only the remaining
        # days at the blended pace -- rather than re-extrapolating the whole term at a single
        # rate, which would let one unusual stretch skew the entire lease's projection.
        projected_total_km = km_driven + blended_pace_km_per_day * days_remaining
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
            "recent_pace_km_per_day": round(recent_pace_km_per_day, 2),
            "recent_pace_window_days": round(recent_span_days, 1),
            "trend_pace_km_per_day": self._trend_pace_km_per_day,
            "trend_months": self._trend_months,
            "blended_pace_km_per_day": round(blended_pace_km_per_day, 2),
            "trend_weight": round(trend_weight, 2),
            "trend_months_available": len(self._trend_months),
            "allowed_km_per_day_remaining": round(allowed_km_per_day_remaining, 2),
            "projected_total_km": round(projected_total_km, 1),
            "projected_over_under_km": round(projected_over_under_km, 1),
            "usage_percent": round(usage_percent, 1),
            "projected_extra_cost": round(projected_extra_cost, 2),
            "over_budget_pace": projected_over_under_km > 0,
        }
