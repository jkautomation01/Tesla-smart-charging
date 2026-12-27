"""Binary sensor for the Lease Mileage Tracker integration."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import LeaseMileageConfigEntry
from .const import DOMAIN
from .coordinator import LeaseMileageCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LeaseMileageConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([LeaseMileageOverBudgetBinarySensor(coordinator, entry)])


class LeaseMileageOverBudgetBinarySensor(
    CoordinatorEntity[LeaseMileageCoordinator], BinarySensorEntity
):
    """On when the current pace projects to finish over the lease's km budget."""

    _attr_has_entity_name = True
    _attr_translation_key = "over_budget_pace"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: LeaseMileageCoordinator, entry: LeaseMileageConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_over_budget_pace"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Lease Mileage Tracker",
            model="Mileage Budget",
        )

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.data.get("over_budget_pace")
