from datetime import timedelta

import pytest

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.service_info.mqtt import MqttServiceInfo
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.switchbot_mqtt.const import DOMAIN

MAC2 = "AABBCC445566"


def entry_for(mac, title):
    mac = mac.replace(":", "")
    return MockConfigEntry(domain=DOMAIN, title=title, unique_id=mac,
                           data={"mac": ":".join(mac[i:i + 2] for i in range(0, 12, 2)), "device_id": mac})


async def setup(hass, entry):
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def discovery(mac, rule="bi_wifi_data_report", leaf="link_to_shadow"):
    return MqttServiceInfo(topic=f"$aws/rules/{rule}/switchlink/{mac}/{leaf}", payload=b"BCD xyz",
                           qos=0, retain=False, subscribed_topic="$aws/rules/+/switchlink/+/+", timestamp=0)


async def test_sensoren_und_schalter(hass, plug):
    entry = await setup(hass, entry_for("AABBCC112233", "Plug 1"))
    assert hass.states.get("switch.plug_1").state == STATE_OFF
    assert hass.states.get("sensor.plug_1_power").state == "57.5"
    assert hass.states.get("sensor.plug_1_voltage").state == "230.1"
    assert hass.states.get("sensor.plug_1_current").state == "0.25"
    e = hass.states.get("sensor.plug_1_energy_today")
    assert e.state == "2.0" and e.attributes["state_class"] == "total_increasing"
    assert {t for t, _ in plug.published} == {"switchlink/AABBCC112233/app_to_link"}

    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.plug_1"}, blocking=True)
    assert plug.is_on and hass.states.get("switch.plug_1").state == STATE_ON
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.plug_1"}, blocking=True)
    assert not plug.is_on and hass.states.get("switch.plug_1").state == STATE_OFF

    plug.stumm = True
    for _ in range(40):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
        await hass.async_block_till_done(wait_background_tasks=True)
        if hass.states.get("sensor.plug_1_power").state == STATE_UNAVAILABLE:
            break
    assert hass.states.get("sensor.plug_1_power").state == STATE_UNAVAILABLE
    plug.stumm = False
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=3))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.plug_1_power").state == "57.5"

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert plug.callbacks == {}


async def test_mehrere_plugs_getrennt(hass, plug):
    await setup(hass, entry_for("AABBCC112233", "Plug 1"))
    await setup(hass, entry_for(MAC2, "Plug 2"))
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.plug_2"}, blocking=True)
    assert plug.on == {MAC2: True}
    assert hass.states.get("switch.plug_2").state == STATE_ON
    assert hass.states.get("switch.plug_1").state == STATE_OFF
    assert len(plug.callbacks) == 2


async def test_gefunden_und_benannt(hass, plug):
    MockConfigEntry(domain="mqtt").add_to_hass(hass)
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_MQTT},
                                                  data=discovery("AABBCC112233"))
    assert r["type"] is FlowResultType.FORM and r["step_id"] == "confirm"
    assert r["description_placeholders"] == {"mac": "AA:BB:CC:11:22:33"}
    # weitere Meldung desselben Plugs startet keinen zweiten Eintrag
    r2 = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_MQTT},
                                                   data=discovery("AABBCC112233", "bi_wifi_activate_iot_cert_v1", "link_to_verify"))
    assert r2["type"] is FlowResultType.ABORT and r2["reason"] == "already_in_progress"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"name": "Waschmaschine"})
    assert r["type"] is FlowResultType.CREATE_ENTRY and r["title"] == "Waschmaschine"
    await hass.async_block_till_done()
    assert hass.states.get("switch.waschmaschine").state == STATE_OFF
    assert not any("570f7001" in p for _, p in plug.published)  # beim Einrichten nicht geschaltet
    # schon eingerichtet -> neue Meldungen werden ignoriert
    r3 = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_MQTT},
                                                   data=discovery("AABBCC112233"))
    assert r3["reason"] == "already_configured"


async def test_keine_plug_meldung(hass, plug):
    r = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_MQTT},
        data=MqttServiceInfo(topic="$aws/rules/x/switchlink/kaputt/y", payload=b"", qos=0, retain=False,
                             subscribed_topic="$aws/rules/+/switchlink/+/+", timestamp=0))
    assert r["reason"] == "not_a_plug"


async def test_auswahl_der_gefundenen(hass, plug):
    MockConfigEntry(domain="mqtt").add_to_hass(hass)
    for mac in ("AABBCC112233", MAC2):
        await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_MQTT}, data=discovery(mac))
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert r["step_id"] == "user"
    auswahl = r["data_schema"].schema["plug"].container
    assert set(auswahl) == {"AABBCC112233", MAC2, "manual"}
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"plug": MAC2})
    assert r["step_id"] == "confirm"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"name": "Plug Keller"})
    assert r["type"] is FlowResultType.CREATE_ENTRY and r["data"]["mac"] == "AA:BB:CC:44:55:66"
    await hass.async_block_till_done()
    # Suchergebnis fuer MAC2 ist weg, das fuer Plug 1 bleibt
    offen = {f["context"]["unique_id"] for f in hass.config_entries.flow.async_progress_by_handler(DOMAIN)}
    assert offen == {"AABBCC112233"}
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert set(r["data_schema"].schema["plug"].container) == {"AABBCC112233", "manual"}


async def test_von_hand(hass, plug):
    MockConfigEntry(domain="mqtt").add_to_hass(hass)
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert r["step_id"] == "manual"  # nichts gefunden
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"mac": "zz"})
    assert r["errors"] == {"mac": "invalid_mac"}
    plug.stumm = True
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"mac": "aa:bb:cc:11:22:33"})
    assert r["errors"] == {"base": "no_reply"}
    plug.stumm = False
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"mac": "aa:bb:cc:11:22:33", "name": ""})
    assert r["type"] is FlowResultType.CREATE_ENTRY and r["title"] == "SwitchBot Plug 2233"


async def test_ohne_mqtt_abbruch(hass, plug):
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "mqtt_not_configured"


async def test_umbenennen(hass, plug):
    entry = await setup(hass, entry_for("AABBCC112233", "Plug 1"))
    r = await entry.start_reconfigure_flow(hass)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"name": "Kaffeemaschine", "device_id": "AABBCC112233"})
    assert r["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.title == "Kaffeemaschine"
    dev = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, "AABBCC112233"), entry.entry_id)
    assert dev.name == "Kaffeemaschine"


async def test_deaktivieren_und_loeschen(hass, plug):
    entry = await setup(hass, entry_for("AABBCC112233", "Plug 1"))
    await hass.config_entries.async_set_disabled_by(entry.entry_id, ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED and plug.callbacks == {}
    await hass.config_entries.async_set_disabled_by(entry.entry_id, None)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("switch.plug_1").state == STATE_OFF
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert plug.callbacks == {}
    assert not er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert not dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)



async def test_nach_stromausfall(hass, plug):
    await setup(hass, entry_for("AABBCC112233", "Plug 1"))
    e = "select.plug_1_after_power_loss"
    assert hass.states.get(e).state == "restore"  # Vorgabe der Firmware
    assert hass.states.get(e).attributes["options"] == ["on", "off", "restore"]
    await hass.services.async_call("select", "select_option", {"entity_id": e, "option": "off"}, blocking=True)
    assert hass.states.get(e).state == "off" and plug.power_on["AABBCC112233"] == 1
    assert any(p.endswith("0c570f701001ff") for _, p in plug.published)
    # Plug speichert nicht -> Fehler, Anzeige bleibt beim tatsaechlichen Wert
    plug.ignoriert_power_on = True
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("select", "select_option", {"entity_id": e, "option": "on"}, blocking=True)
    assert hass.states.get(e).state == "off"


async def test_einstellungen(hass, plug):
    entry = await setup(hass, entry_for("AABBCC112233", "Plug 1"))
    r = await hass.config_entries.options.async_init(entry.entry_id)
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"scan_interval": 60})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data.update_interval == timedelta(seconds=60)


async def test_einstellung_nicht_lesbar(hass, plug):
    plug.power_on_stumm = True
    await setup(hass, entry_for("AABBCC112233", "Plug 1"))
    assert hass.states.get("select.plug_1_after_power_loss").state == "unknown"
    assert hass.states.get("sensor.plug_1_power").state == "57.5"  # Rest laeuft normal
    n = sum("570f7010ffff" in p for _, p in plug.published)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert sum("570f7010ffff" in p for _, p in plug.published) == n  # kein neuer Versuch vor 10 Minuten


async def test_led(hass, plug):
    await setup(hass, entry_for("AABBCC112233", "Plug 1"))
    e = "select.plug_1_led"
    assert hass.states.get(e).state == "switch_state"  # aus dem Plug gelesen
    assert hass.states.get(e).attributes["options"] == ["switch_state", "off"]
    assert not any("570f70020" in p for _, p in plug.published)  # beim Start nur gelesen
    await hass.services.async_call("select", "select_option", {"entity_id": e, "option": "off"}, blocking=True)
    assert hass.states.get(e).state == "off" and plug.led["AABBCC112233"] == 2
    assert any(p.endswith("0a570f700202") for _, p in plug.published)
    await hass.services.async_call("select", "select_option", {"entity_id": e, "option": "switch_state"}, blocking=True)
    assert hass.states.get(e).state == "switch_state" and plug.led["AABBCC112233"] == 1
    # Plug speichert nicht -> Fehler, Anzeige zeigt den tatsaechlichen Wert
    plug.ignoriert_led = True
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("select", "select_option", {"entity_id": e, "option": "off"}, blocking=True)
    assert hass.states.get(e).state == "switch_state"


async def test_led_anzeige_nach_fehler(hass, plug):
    """Meldet der Plug nach dem Schreiben etwas Unerwartetes, zeigt die Auswahl den gelesenen Wert."""
    plug.led["AABBCC112233"] = 7
    await setup(hass, entry_for("AABBCC112233", "Plug 1"))
    e = "select.plug_1_led"
    plug.ignoriert_led = True
    plug.led["AABBCC112233"] = 2
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("select", "select_option", {"entity_id": e, "option": "switch_state"}, blocking=True)
    assert hass.states.get(e).state == "off"  # wieder waehlbar: "switch_state"


async def test_led_unbekannter_wert(hass, plug):
    plug.led["AABBCC112233"] = 7
    await setup(hass, entry_for("AABBCC112233", "Plug 1"))
    assert hass.states.get("select.plug_1_led").state == "unknown"  # Wert 07 unbekannt
    assert hass.states.get("select.plug_1_after_power_loss").state == "restore"
