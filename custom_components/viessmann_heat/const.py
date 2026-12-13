"""Constants for the ViessmannHeat integration."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "viessmann_heat"

PLATFORMS: list[Platform] = [
    Platform.CLIMATE,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
]

CONF_PHONE = "phone"
CONF_PASSWORD = "password"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_HOLD_MINUTES = "optimistic_hold_minutes"

DEFAULT_SCAN_INTERVAL = 30
MIN_SCAN_INTERVAL = 10
DEFAULT_HOLD_MINUTES = 30
MAX_HOLD_MINUTES = 120
BOILER_LIST_CACHE_SECONDS = 600
VERIFY_REFRESH_DELAY = 8.0

BASE_URL = "https://api.viessmann.cn"
INNER_KEY = "81F862CB8ABBE1FD66E7C452431CE679"
USER_AGENT = "FeiSiMan/5.1.3 (iPhone; iOS 27.2; Scale/3.00)"

MODE_SUMMER = 15  # 夏季模式：仅生活热水，关闭供暖
MODE_WINTER = 20  # 冬季模式：供暖 + 生活热水
MODE_DHW_OFF = 25  # 关闭生活热水

MODE_NAMES = {
    MODE_SUMMER: "夏季模式",
    MODE_WINTER: "冬季模式",
}
