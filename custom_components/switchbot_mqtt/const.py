"""Constants for the SwitchBot plug on a self-hosted MQTT broker."""
from datetime import timedelta

DOMAIN = "switchbot_mqtt"

CONF_MAC = "mac"
CONF_DEVICE_ID = "device_id"
CONF_SCAN_INTERVAL = "scan_interval"
DEFAULT_NAME = "SwitchBot Plug Mini"
DEFAULT_SCAN_INTERVAL = 30  # seconds; how much polling the plug tolerates long-term is untested
MIN_SCAN_INTERVAL = 10
MAX_SCAN_INTERVAL = 3600

REQUEST_TIMEOUT = 8  # seconds to wait for the plug's reply
REQUEST_ATTEMPTS = 2
SUBSCRIBE_TIMEOUT = 10  # seconds to wait for the broker to confirm the reply subscription
SWITCH_CONFIRM_TIMEOUT = 5  # seconds until the new switch state must be confirmed

TOPIC_COMMAND = "switchlink/{device_id}/app_to_link"
TOPIC_REPLY = "switchlink/{device_id}/link_to_app"


def scan_interval(seconds: int) -> timedelta:
    return timedelta(seconds=max(MIN_SCAN_INTERVAL, min(MAX_SCAN_INTERVAL, int(seconds))))
