"""The Lease Mileage Tracker integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, EventStateChangedData
from homeassistant.helpers.event import async_track_state_change_event

from .const import DOMAIN
from .coordinator import LeaseMileageCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BINARY_SENSOR]

type LeaseMileageConfigEntry = ConfigEntry[LeaseMileageCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: LeaseMileageConfigEntry) -> bool:
    coordinator = LeaseMileageCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    async def _handle_source_update(event: Event[EventStateChangedData]) -> None:
        await coordinator.async_request_refresh()

    entry.async_on_unload(
        async_track_state_change_event(
            hass, [coordinator.odometer_entity_id], _handle_source_update
        )
    )
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_update_listener(hass: HomeAssistant, entry: LeaseMileageConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: LeaseMileageConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
