import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import DEFAULT_HOST, DEFAULT_PORT, DOMAIN


class BtcTradingEngineConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = user_input[CONF_PORT]
            url = f"http://{host}:{port}/api/status"
            try:
                session = async_get_clientsession(self.hass)
                async with session.get(url, timeout=5) as response:
                    if response.status != 200:
                        errors["base"] = "cannot_connect"
                    else:
                        data = await response.json()
                        if data.get("pair") not in ("BTC/EUR", None):
                            errors["base"] = "invalid_response"
                        else:
                            await self.async_set_unique_id(f"{host}:{port}")
                            self._abort_if_unique_id_configured()
                            return self.async_create_entry(
                                title="BTC Trading Engine",
                                data={CONF_HOST: host, CONF_PORT: port},
                            )
            except Exception:
                errors["base"] = "cannot_connect"

        schema = vol.Schema({
            vol.Required(CONF_HOST, default=DEFAULT_HOST): str,
            vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(int, vol.Range(min=1, max=65535)),
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)
