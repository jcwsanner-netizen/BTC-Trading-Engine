from datetime import timedelta
import logging

import aiohttp
from homeassistant.components.sensor import SensorEntity
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities):
    host = entry.data[CONF_HOST]
    port = entry.data[CONF_PORT]
    session = async_get_clientsession(hass)
    url = f"http://{host}:{port}/api/status"

    async def async_update_data():
        try:
            async with session.get(url, timeout=10) as response:
                response.raise_for_status()
                return await response.json()
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise UpdateFailed(f"Cannot read BTC Trading Engine status: {err}") from err

    coordinator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        name="BTC Trading Engine",
        config_entry=entry,
        update_method=async_update_data,
        update_interval=timedelta(seconds=60),
    )
    await coordinator.async_config_entry_first_refresh()
    async_add_entities([
        BtcEngineSensor(coordinator, "price_eur", "BTC koers", "EUR", "mdi:bitcoin"),
        BtcEngineSensor(coordinator, "signal", "Trading signaal", None, "mdi:chart-line"),
        BtcEngineSensor(coordinator, "equity_eur", "Paper portefeuille", "EUR", "mdi:wallet"),
        BtcEngineSensor(coordinator, "pnl_eur", "Paper resultaat", "EUR", "mdi:cash"),
        BtcEngineSensor(coordinator, "pnl_percent", "Paper resultaat percentage", "%", "mdi:percent"),
        BtcEngineSensor(coordinator, "cash_eur", "Paper cash", "EUR", "mdi:cash-multiple"),
        BtcEngineSensor(coordinator, "btc", "Paper BTC", "BTC", "mdi:bitcoin"),
        BtcEngineSensor(coordinator, "rsi14", "RSI 14", None, "mdi:chart-bell-curve"),
    ])


class BtcEngineSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, key, name, unit, icon):
        super().__init__(coordinator)
        self.key = key
        self._attr_name = name
        self._attr_native_unit_of_measurement = unit
        self._attr_icon = icon
        self._attr_unique_id = f"btc_trading_engine_{key}"

    @property
    def native_value(self):
        return self.coordinator.data.get(self.key)

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data
        return {
            "reason": data.get("reason"),
            "updated_at": data.get("updated_at"),
            "paper_trading": data.get("paper_trading"),
        }
