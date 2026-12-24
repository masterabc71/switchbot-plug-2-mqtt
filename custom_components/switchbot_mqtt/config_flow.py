"""Einrichtung ueber die Oberflaeche: gefundene Plugs auswaehlen oder MAC eingeben."""
from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.components import mqtt
from homeassistant.config_entries import (
    SOURCE_MQTT,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.service_info.mqtt import MqttServiceInfo

from .client import PlugClient, PlugError
from .const import (
    CONF_DEVICE_ID,
    CONF_MAC,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)
from .protocol import ProtocolError, format_mac, normalize_mac

# Meldungen, die ein Plug beim Verbinden von selbst sendet, z. B.
# $aws/rules/bi_wifi_data_report/switchlink/AABBCC112233/link_to_shadow
DISCOVERY_TOPIC = re.compile(r"\$aws/rules/[^/]+/switchlink/([0-9A-Fa-f]{12})/[^/]+")
_DEVICE_ID = re.compile(r"[\w.:-]{1,64}")
CONF_PLUG = "plug"
MANUAL = "manual"


def default_name(mac: str) -> str:
    return f"SwitchBot Plug {normalize_mac(mac)[-4:]}"


class SwitchbotMqttConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._mac: str | None = None

    # ---- automatisch gefunden ----------------------------------------------------
    async def async_step_mqtt(self, discovery_info: MqttServiceInfo) -> ConfigFlowResult:
        m = DISCOVERY_TOPIC.fullmatch(discovery_info.topic)
        if not m:
            return self.async_abort(reason="not_a_plug")
        mac = normalize_mac(m[1])
        await self.async_set_unique_id(mac)
        self._abort_if_unique_id_configured()
        self._mac = mac
        self.context["title_placeholders"] = {"name": default_name(mac), "mac": format_mac(mac)}
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        assert self._mac
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await self._async_test(self._mac, self._mac)
            if not errors:
                return self._create(self._mac, self._mac, user_input[CONF_NAME])
        name = (user_input or {}).get(CONF_NAME, default_name(self._mac))
        return self.async_show_form(
            step_id="confirm",
            data_schema=vol.Schema({vol.Required(CONF_NAME, default=name): str}),
            description_placeholders={"mac": format_mac(self._mac)},
            errors=errors,
        )

    # ---- von Hand hinzugefuegt --------------------------------------------------
    def _found_plugs(self) -> dict[str, str]:
        """Plugs, die per MQTT gefunden, aber noch nicht eingerichtet sind."""
        configured = self._async_current_ids(include_ignore=False)
        found: dict[str, str] = {}
        for flow in self._async_in_progress(include_uninitialized=True):
            mac = flow["context"].get("unique_id")
            if flow["context"].get("source") == SOURCE_MQTT and mac and mac not in configured:
                found[mac] = f"{format_mac(mac)} ({default_name(mac)})"
        return found

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if not self.hass.config_entries.async_entries(mqtt.DOMAIN):
            return self.async_abort(reason="mqtt_not_configured")
        found = self._found_plugs()
        if not found:
            return await self.async_step_manual()
        if user_input is not None:
            if user_input[CONF_PLUG] == MANUAL:
                return await self.async_step_manual()
            self._mac = user_input[CONF_PLUG]
            # Das Suchergebnis zu diesem Plug ist noch offen; HA bricht es beim Anlegen selbst ab.
            await self.async_set_unique_id(self._mac, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            return await self.async_step_confirm()
        choices = {**found, MANUAL: "Anderen Plug von Hand eingeben"}
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_PLUG): vol.In(choices)}),
            description_placeholders={"count": str(len(found))},
        )

    async def async_step_manual(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                mac = normalize_mac(user_input[CONF_MAC])
            except ValueError:
                errors[CONF_MAC] = "invalid_mac"
            else:
                device_id = (user_input.get(CONF_DEVICE_ID) or mac).strip()
                if not _DEVICE_ID.fullmatch(device_id):
                    errors[CONF_DEVICE_ID] = "invalid_device_id"
                else:
                    await self.async_set_unique_id(mac, raise_on_progress=False)
                    self._abort_if_unique_id_configured()
                    errors = await self._async_test(mac, device_id)
                    if not errors:
                        return self._create(mac, device_id, user_input.get(CONF_NAME) or default_name(mac))
        d = user_input or {}
        schema = vol.Schema(
            {
                vol.Required(CONF_MAC, default=d.get(CONF_MAC, "")): str,
                vol.Optional(CONF_NAME, default=d.get(CONF_NAME, "")): str,
                vol.Optional(CONF_DEVICE_ID, default=d.get(CONF_DEVICE_ID, "")): str,
            }
        )
        return self.async_show_form(step_id="manual", data_schema=schema, errors=errors)

    # ---- Name oder ID spaeter aendern -------------------------------------------
    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            device_id = (user_input.get(CONF_DEVICE_ID) or normalize_mac(entry.data[CONF_MAC])).strip()
            if not _DEVICE_ID.fullmatch(device_id):
                errors[CONF_DEVICE_ID] = "invalid_device_id"
            else:
                return self.async_update_reload_and_abort(
                    entry,
                    title=user_input[CONF_NAME],
                    data_updates={CONF_DEVICE_ID: device_id},
                )
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default=entry.title): str,
                vol.Optional(CONF_DEVICE_ID, default=entry.data[CONF_DEVICE_ID]): str,
            }
        )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=schema,
            description_placeholders={"mac": entry.data[CONF_MAC]},
            errors=errors,
        )

    # ---- gemeinsam --------------------------------------------------------------
    def _create(self, mac: str, device_id: str, name: str) -> ConfigFlowResult:
        return self.async_create_entry(
            title=name.strip() or default_name(mac),
            data={CONF_MAC: format_mac(mac), CONF_DEVICE_ID: device_id},
        )

    async def _async_test(self, mac: str, device_id: str) -> dict[str, str]:
        """Fragt einmal den Schaltzustand ab. Schaltet nichts."""
        if not await mqtt.async_wait_for_mqtt_client(self.hass):
            return {"base": "mqtt_not_connected"}
        client = PlugClient(self.hass, mac, device_id)
        try:
            await client.async_start()
            await client.async_get_state()
        except (PlugError, ProtocolError):
            return {"base": "no_reply"}
        finally:
            client.async_stop()
        return {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return SwitchbotMqttOptionsFlow()


class SwitchbotMqttOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SCAN_INTERVAL, default=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
                ): vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL)),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
