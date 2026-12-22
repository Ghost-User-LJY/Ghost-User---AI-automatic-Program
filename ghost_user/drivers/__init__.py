"""Platform device drivers and their factory."""
from __future__ import annotations

from typing import TYPE_CHECKING

from .base import DeviceDriver, DriverCapabilities
from .android import AndroidDriver, SERIAL, adb, adb_path, android_sdk_root, devices

if TYPE_CHECKING:
    from ..engine import Config

Android = AndroidDriver
SUPPORTED_PLATFORMS = frozenset({"android"})


def create_driver(config: Config) -> DeviceDriver:
    platform = getattr(config, "platform", "android")
    if platform == "android":
        return AndroidDriver(config)
    raise ValueError("지원하지 않는 기기 플랫폼입니다.")


__all__ = [
    "Android",
    "AndroidDriver",
    "DeviceDriver",
    "android_sdk_root",
    "DriverCapabilities",
    "SERIAL",
    "SUPPORTED_PLATFORMS",
    "adb",
    "adb_path",
    "create_driver",
    "devices",
]
