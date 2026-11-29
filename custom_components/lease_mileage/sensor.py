"""Sensor entities for the Lease Mileage Tracker integration."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import LeaseMileageConfigEntry
from .const import DOMAIN, RECENT_PACE_WINDOW_DAYS
from .coordinator import LeaseMileageCoordinator

SENSOR_DESCRIPTIONS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="km_driven",
        translation_key="km_driven",
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:map-marker-distance",
    ),
    SensorEntityDescription(
        key="km_remaining",
        translation_key="km_remaining",
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:map-marker-distance",
    ),
    SensorEntityDescription(
        key="days_remaining",
        translation_key="days_remaining",
        native_unit_of_measurement="d",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:calendar-end",
    ),
    SensorEntityDescription(
        key="pace_km_per_day",
        translation_key="pace_km_per_day",
        native_unit_of_measurement="km/d",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:speedometer",
    ),
    SensorEntityDescription(
        key="recent_pace_km_per_day",
        translation_key="recent_pace_km_per_day",
        native_unit_of_measurement="km/d",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:trending-up",
    ),
    SensorEntityDescription(
        key="trend_pace_km_per_day",
        translation_key="trend_pace_km_per_day",
        native_unit_of_measurement="km/d",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:chart-line",
    ),
    SensorEntityDescription(
        key="blended_pace_km_per_day",
        translation_key="blended_pace_km_per_day",
        native_unit_of_measurement="km/d",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:scale-balance",
    ),
    SensorEntityDescription(
        key="allowed_km_per_day_remaining",
        translation_key="allowed_km_per_day_remaining",
        native_unit_of_measurement="km/d",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:speedometer-medium",
    ),
    SensorEntityDescription(
        key="projected_total_km",
        translation_key="projected_total_km",
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:map-marker-path",
    ),
    SensorEntityDescription(
        key="projected_over_under_km",
        translation_key="projected_over_under_km",
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:alert-decagram-outline",
    ),
    SensorEntityDescription(
        key="usage_percent",
        translation_key="usage_percent",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:gauge",
    ),
    SensorEntityDescription(
        key="projected_extra_cost",
        translation_key="projected_extra_cost",
        native_unit_of_measurement="EUR",
        device_class=SensorDeviceClass.MONETARY,
        icon="mdi:cash-multiple",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LeaseMileageConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        LeaseMileageSensor(coordinator, entry, description)
        for description in SENSOR_DESCRIPTIONS
    )


class LeaseMileageSensor(CoordinatorEntity[LeaseMileageCoordinator], SensorEntity):
    """A single derived lease mileage metric."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: LeaseMileageCoordinator,
        entry: LeaseMileageConfigEntry,
        description: SensorEntityDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Lease Mileage Tracker",
            model="Mileage Budget",
        )

    @property
    def native_value(self):
        return self.coordinator.data.get(self.entity_description.key)

    @property
    def extra_state_attributes(self) -> dict | None:
        if self.entity_description.key == "km_driven":
            return {
                "source_entity": self.coordinator.odometer_entity_id,
                "lease_start": self.coordinator.start_date.isoformat(),
                "lease_end": self.coordinator.end_date.isoformat(),
                "start_odometer_km": self.coordinator.start_odometer_km,
                "total_allowed_km": self.coordinator.total_allowed_km,
                "days_elapsed": self.coordinator.data.get("days_elapsed"),
                "total_term_days": self.coordinator.data.get("total_term_days"),
            }
        if self.entity_description.key == "recent_pace_km_per_day":
            return {
                "window_days_configured": RECENT_PACE_WINDOW_DAYS,
                "window_days_actual": self.coordinator.data.get("recent_pace_window_days"),
            }
        if self.entity_description.key == "trend_pace_km_per_day":
            return {"months": self.coordinator.data.get("trend_months")}
        if self.entity_description.key == "blended_pace_km_per_day":
            return {
                "trend_weight": self.coordinator.data.get("trend_weight"),
                "trend_months_available": self.coordinator.data.get("trend_months_available"),
                "recent_pace_km_per_day": self.coordinator.data.get("recent_pace_km_per_day"),
                "trend_pace_km_per_day": self.coordinator.data.get("trend_pace_km_per_day"),
            }
        return None
