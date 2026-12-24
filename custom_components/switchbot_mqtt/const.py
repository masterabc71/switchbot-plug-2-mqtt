"""Konstanten fuer SwitchBot Plug (eigener MQTT)."""
from datetime import timedelta

DOMAIN = "switchbot_mqtt"

CONF_MAC = "mac"
CONF_DEVICE_ID = "device_id"
CONF_SCAN_INTERVAL = "scan_interval"
DEFAULT_NAME = "SwitchBot Plug Mini"
DEFAULT_SCAN_INTERVAL = 30  # Sekunden; wie viel der Plug dauerhaft vertraegt, ist nicht erprobt
MIN_SCAN_INTERVAL = 10
MAX_SCAN_INTERVAL = 3600

REQUEST_TIMEOUT = 8  # Sekunden bis zur Antwort des Plugs
REQUEST_ATTEMPTS = 2
SWITCH_CONFIRM_TIMEOUT = 5  # Sekunden, bis der neue Schaltzustand bestaetigt sein muss

TOPIC_COMMAND = "switchlink/{device_id}/app_to_link"
TOPIC_REPLY = "switchlink/{device_id}/link_to_app"


def scan_interval(seconds: int) -> timedelta:
    return timedelta(seconds=max(MIN_SCAN_INTERVAL, min(MAX_SCAN_INTERVAL, int(seconds))))
